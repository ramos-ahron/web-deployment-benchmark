#!/usr/bin/env python3
"""Aggregate k6 + monitoring data and make figures/tables.
usage (repo root): python analysis/analyze.py [results_dir=results] [matrix=load-tests/run_matrix.csv]
needs: pandas numpy matplotlib

Per run (results/<run_id>/): metadata.txt, raw.json.gz, summary.json, <run_id>_{web,db,load}.csv
Only k6 points tagged phase=measure are used; the monitoring window is the first..last such point.
"""
import gzip, json, re, sys
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt

RES = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
MATRIX = Path(sys.argv[2] if len(sys.argv) > 2 else "load-tests/run_matrix.csv")
OUT = Path("analysis/output"); OUT.mkdir(parents=True, exist_ok=True)
ROLES = ("web", "db", "load")
HOT = {"db": 80.0, "load": 70.0}   # flag if p95 of 1-s CPU samples exceeds this (%); load-generator limit 70% per the proposal
SLA_P95_MS, SLA_ERR_PCT = 1000.0, 1.0   # proposal: "max sustainable RPS" criterion = p95 < 1 s and error rate < 1%
GROUP = ["workload", "deployment", "resource_size", "users"]
MON_STATS = ["samples", "coverage", "cpu_mean", "cpu_p95", "cpu_max", "mem_mean_mb", "mem_max_mb", "mem_mean_pct"]
MON_COLS = [f"{r}_{s}" for r in ROLES for s in MON_STATS]
COMPLETED_EXIT = {0, 99}      # 0 = clean, 99 = thresholds crossed (errors/latency under load): both are completed runs
ABORT_MARKERS = ("ABORTED", "INVALID")
ABORT_STATUS = {"aborted", "invalid", "incomplete"}
MIN_WINDOW_FRAC = 0.9


def ci95(s):
    """Half-width of the 95% t-interval across repetitions (NaN if n < 2)."""
    s = s.dropna(); n = len(s)
    if n < 2: return float("nan")
    try:
        from scipy.stats import t; tc = t.ppf(0.975, n - 1)
    except Exception:
        tc = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26}.get(n - 1, 1.96)
    return float(tc * s.std(ddof=1) / np.sqrt(n))
KEEP = {"http_req_duration", "http_reqs", "http_req_failed", "app_check_failed"}

def secs(s):
    m = re.fullmatch(r"(\d+)([smh])", s.strip())
    return int(m[1]) * {"s": 1, "m": 60, "h": 3600}[m[2]] if m else None

def read_meta(p):
    d = {}
    for line in p.read_text().splitlines():
        if "=" in line:
            k, v = line.split("=", 1); d[k.strip()] = v.strip()
    return d

def load_k6(path):
    dur, failed, app, times, nreq = [], [], [], [], 0
    with gzip.open(path, "rt") as f:
        for line in f:
            if '"Point"' not in line: continue
            o = json.loads(line)
            m = o.get("metric")
            if m not in KEEP: continue
            d = o["data"]
            if d.get("tags", {}).get("phase") != "measure": continue
            times.append(d["time"])
            if m == "http_req_duration": dur.append(d["value"])
            elif m == "http_reqs": nreq += d["value"]
            elif m == "http_req_failed": failed.append(d["value"])
            elif m == "app_check_failed": app.append(d["value"])
    if not times: return None
    t = pd.to_datetime(pd.Series(times), utc=True, format="ISO8601")
    return dict(dur=np.array(dur), nreq=int(nreq), http_fail=float(np.sum(failed)), app_fail=float(np.sum(app)),
                t0=t.min().timestamp(), t1=t.max().timestamp())

def mon_stats(path, t0, t1, role, nominal_s):
    """Monitoring summary for one role. Returns {} if the file is missing, empty or unreadable (-> NaN later)."""
    if not path.exists(): return {}
    try:
        d = pd.read_csv(path)
        d = d[(d.ts_epoch >= t0) & (d.ts_epoch <= t1)]
        if d.empty: return {f"{role}_samples": 0}
        return {f"{role}_samples": len(d), f"{role}_coverage": len(d) / nominal_s,
                f"{role}_cpu_mean": d.cpu_pct.mean(), f"{role}_cpu_p95": d.cpu_pct.quantile(.95), f"{role}_cpu_max": d.cpu_pct.max(),
                f"{role}_mem_mean_mb": d.mem_used_mb.mean(), f"{role}_mem_max_mb": d.mem_used_mb.max(),
                f"{role}_mem_mean_pct": d.mem_used_pct.mean()}
    except Exception as e:
        print(f"WARNING: {path} unreadable ({type(e).__name__}: {e}); treating as unavailable", file=sys.stderr)
        return {}

def exit_code(m):
    try: return int(m.get("k6_exit_code", ""))
    except ValueError: return -1

def invalid_reason(d, m, k, nominal):
    """Return why a trial must be excluded, or None. HTTP errors are NOT a reason."""
    if any((d / f).exists() for f in ABORT_MARKERS): return "abort marker file present"
    if m.get("status", "").lower() in ABORT_STATUS: return f"metadata status={m['status']}"
    ex = exit_code(m)
    if ex not in COMPLETED_EXIT: return f"k6 exit code {ex} (aborted, killed or script error; -1 = not recorded)"
    if k["nreq"] == 0: return "no requests recorded in measure phase"
    if k["t1"] - k["t0"] < MIN_WINDOW_FRAC * nominal: return f"measure window {k['t1'] - k['t0']:.0f}s < {MIN_WINDOW_FRAC:.0%} of nominal {nominal}s (truncated)"
    return None

def pct(a, q): return float(np.percentile(a, q)) if len(a) else float("nan")


rows, status = [], []
def note(rid, action, issue): status.append(dict(run_id=rid, action=action, issue=issue))

matrix = pd.read_csv(MATRIX) if MATRIX.exists() else None
if matrix is None:
    print(f"WARNING: {MATRIX} not found: cannot exclude runs that are not in the matrix (e.g. pilot runs). Pass the final matrix as argument 2.", file=sys.stderr)
in_matrix = set(matrix.run_id) if matrix is not None else None
size_by_run = dict(zip(matrix.run_id, matrix.resource_size)) if matrix is not None and "resource_size" in matrix.columns else {}

for d in sorted(p for p in RES.iterdir() if p.is_dir()):
    mp, rp = d / "metadata.txt", d / "raw.json.gz"
    if not (mp.exists() and rp.exists()):
        note(d.name, "excluded", "missing metadata.txt or raw.json.gz"); continue
    m = read_meta(mp); rid = m.get("run_id", d.name)
    if in_matrix is not None and rid not in in_matrix:
        note(rid, "excluded", "not in run matrix (pilot or stray run)"); continue
    try:
        k = load_k6(rp)
    except (EOFError, OSError, ValueError) as e:      # truncated gzip / half-written JSON = interrupted run
        note(rid, "excluded", f"raw.json.gz unreadable or truncated ({type(e).__name__})"); continue
    if k is None:
        note(rid, "excluded", "no measure-phase points in raw data"); continue
    try:
        dep, users, rep = m["deployment"], int(m["users"]), int(m["repetition"])
    except (KeyError, ValueError) as e:
        note(rid, "excluded", f"bad metadata ({e!r})"); continue
    nominal = secs(m.get("duration", "")) or (k["t1"] - k["t0"])
    why = invalid_reason(d, m, k, nominal)
    if why:
        note(rid, "excluded", why); continue
    n = k["nreq"]
    rs = m.get("resource_size") or size_by_run.get(rid)
    rs = "unknown" if rs is None or (isinstance(rs, float) and np.isnan(rs)) else str(rs)
    if rs == "unknown": note(rid, "kept", "resource_size not found in metadata.txt or matrix; grouped as 'unknown'")
    r = dict(run_id=rid, deployment=dep, resource_size=rs, users=users, rep=rep,
             workload=m.get("workload", "unknown"), k6_exit=exit_code(m),
             requests=n, mean_ms=float(np.mean(k["dur"])) if len(k["dur"]) else float("nan"),
             p95_ms=pct(k["dur"], 95), p99_ms=pct(k["dur"], 99), median_ms=pct(k["dur"], 50),
             http_fail_pct=100 * k["http_fail"] / n, app_fail_pct=100 * k["app_fail"] / n,
             ok_rps=(n - k["http_fail"] - k["app_fail"]) / nominal, window_s=k["t1"] - k["t0"], nominal_s=nominal)
    for role in ROLES:
        r.update(mon_stats(d / f"{rid}_{role}.csv", k["t0"], k["t1"], role, nominal))
        r[f"{role}_monitoring"] = "available" if r.get(f"{role}_samples", 0) > 0 else "unavailable"
    rows.append(r)
    if r["k6_exit"] == 99: note(rid, "kept", "k6 exit 99 (thresholds crossed); completed run, errors and latency kept")
    if abs(r["window_s"] - nominal) / nominal > 0.05: note(rid, "kept", f"measure window {r['window_s']:.0f}s vs nominal {nominal}s")
    for role in ROLES:
        if r[f"{role}_monitoring"] == "unavailable": note(rid, "kept", f"{role} monitoring unavailable (missing, empty or unreadable)")
        elif r[f"{role}_coverage"] < 0.9: note(rid, "kept", f"{role} monitoring coverage {r[f'{role}_coverage']:.0%} (<90%)")
    for role, lim in HOT.items():
        if r.get(f"{role}_cpu_p95", 0) > lim: note(rid, "kept", f"{role} VM CPU p95 {r[f'{role}_cpu_p95']:.0f}% > {lim:.0f}% (possible bottleneck)")
if matrix is not None:
    done = {r["run_id"] for r in rows}
    for rid in matrix.run_id:
        if rid not in done and not any(s["run_id"] == rid for s in status):
            note(rid, "missing", "in run matrix but no results directory")

status_df = pd.DataFrame(status, columns=["run_id", "action", "issue"])
status_df.to_csv(OUT / "run_status.csv", index=False)
if not rows:
    print(status_df.to_string(index=False)); sys.exit("no usable runs found")

runs = pd.DataFrame(rows)
for c in MON_COLS:                      # guarantee every monitoring column exists even if no run had that file
    if c not in runs: runs[c] = np.nan
runs = runs.sort_values(GROUP + ["rep"])
runs["meets_criterion"] = (runs.p95_ms < SLA_P95_MS) & (runs.http_fail_pct < SLA_ERR_PCT)
runs.to_csv(OUT / "runs.csv", index=False)

def agg(df):
    g = df.groupby(GROUP)
    a = g.agg(n=("rep", "count"),
              mean_ms=("mean_ms", "mean"), p99_ms=("p99_ms", "mean"),
              p95_mean=("p95_ms", "mean"), p95_sd=("p95_ms", "std"), p95_ci95=("p95_ms", ci95), p95_min=("p95_ms", "min"), p95_max=("p95_ms", "max"),
              rps_mean=("ok_rps", "mean"), rps_sd=("ok_rps", "std"), rps_ci95=("ok_rps", ci95),
              web_cpu_mean=("web_cpu_mean", "mean"), web_cpu_sd=("web_cpu_mean", "std"), web_cpu_ci95=("web_cpu_mean", ci95),
              runs_meeting_criterion=("meets_criterion", "sum"),
              web_mem_mb=("web_mem_mean_mb", "mean"), web_mem_sd=("web_mem_mean_mb", "std"),
              db_cpu_mean=("db_cpu_mean", "mean"), db_mem_mb=("db_mem_mean_mb", "mean"),
              http_fail_pct=("http_fail_pct", "mean"), http_fail_sd=("http_fail_pct", "std"), app_fail_pct=("app_fail_pct", "mean"),
              db_cpu_p95_max=("db_cpu_p95", "max"), load_cpu_p95_max=("load_cpu_p95", "max"),
              web_mon_runs=("web_samples", lambda s: int((s.fillna(0) > 0).sum())),
              db_mon_runs=("db_samples", lambda s: int((s.fillna(0) > 0).sum())),
              load_mon_runs=("load_samples", lambda s: int((s.fillna(0) > 0).sum())))
    a = a.reset_index()
    for role in ROLES:
        a[f"{role}_monitoring"] = ["unavailable" if k == 0 else f"{k}/{nn} runs" for k, nn in zip(a[f"{role}_mon_runs"], a["n"])]
    return a
summ = agg(runs); summ.to_csv(OUT / "summary_table.csv", index=False)

def md(df, cols, fmt):
    def cell(c, v):
        if isinstance(v, (float, np.floating)) and np.isnan(v):
            return "unavailable" if c.startswith(tuple(f"{r}_" for r in ROLES)) else "n/a"
        return fmt.get(c, "{}").format(v)
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join(cell(c, r[c]) for c in cols) + " |")
    return "\n".join(lines)
head = summ[GROUP + ["n", "rps_mean", "p95_mean", "p95_ci95", "http_fail_pct", "app_fail_pct", "web_cpu_mean", "web_mem_mb", "web_monitoring"]]
(OUT / "summary_table.md").write_text(md(head, list(head.columns),
    {"rps_mean": "{:.1f}", "p95_mean": "{:.0f}", "p95_ci95": "{:.0f}", "http_fail_pct": "{:.2f}", "app_fail_pct": "{:.2f}",
     "web_cpu_mean": "{:.1f}", "web_mem_mb": "{:.0f}"}) + "\n")
tbl = summ[GROUP + ["n", "http_fail_pct", "app_fail_pct", "web_mem_mb", "web_mem_sd", "web_monitoring", "runs_meeting_criterion"]]
(OUT / "error_memory_table.md").write_text(md(tbl, list(tbl.columns),
    {"http_fail_pct": "{:.2f}", "app_fail_pct": "{:.2f}", "web_mem_mb": "{:.0f}", "web_mem_sd": "{:.0f}"}) + "\n")

def plot(wl, col, ylabel, fname):
    sub = runs[runs.workload == wl]
    fig, ax = plt.subplots(figsize=(6, 4))
    keys = sorted(sub[["deployment", "resource_size"]].drop_duplicates().itertuples(index=False, name=None))
    shown = 0
    for i, (dep, rs) in enumerate(keys):
        g = sub[(sub.deployment == dep) & (sub.resource_size == rs)]
        off = (i - (len(keys) - 1) / 2) * 1.2
        lab = f"{dep} / {rs}"
        if g[col].notna().sum() == 0:
            ax.plot([], [], linestyle="none", label=f"{lab} (unavailable)"); continue
        shown += 1
        ax.scatter(g.users + off, g[col], s=14, alpha=.35)
        s = g.groupby("users")[col].agg(["mean", ci95]); sz = g.groupby("users").size()
        ax.errorbar(s.index + off, s["mean"], yerr=s["ci95"].fillna(0), marker="o", capsize=3, label=f"{lab} (n={sz.min()}-{sz.max()})")
    if not shown: ax.text(.5, .5, "data unavailable", transform=ax.transAxes, ha="center", va="center")
    ax.set_xticks(sorted(sub.users.unique())); ax.set_xlabel("Concurrent users (k6 VUs)"); ax.set_ylabel(ylabel)
    ax.set_title(f"{wl}\nmean ± 95% CI (t, n-1 df) across repetitions; dots = individual runs", fontsize=9)
    ax.grid(alpha=.3); ax.legend(fontsize=8); fig.tight_layout(); fig.savefig(OUT / fname, dpi=200); plt.close(fig)

for wl in runs.workload.unique():
    sfx = re.sub(r"[^a-z0-9]+", "-", wl.lower())
    plot(wl, "ok_rps", "Throughput: successful requests/s", f"rps_vs_users_{sfx}.png")
    plot(wl, "p95_ms", "p95 response time (ms)", f"p95_vs_users_{sfx}.png")
    plot(wl, "http_fail_pct", "Failed requests (% of HTTP requests)", f"failrate_vs_users_{sfx}.png")
    plot(wl, "web_cpu_mean", "Web VM CPU, mean over measure phase (%)", f"webcpu_vs_users_{sfx}.png")
    plot(wl, "web_mem_mean_mb", "Web VM memory used, mean (MB)", f"webmem_vs_users_{sfx}.png")
    plot(wl, "db_cpu_mean", "DB VM CPU, mean over measure phase (%)", f"dbcpu_vs_users_{sfx}.png")

pd.set_option("display.width", 200)
print(summ[GROUP + ["n", "rps_mean", "p95_mean", "http_fail_pct", "web_cpu_mean", "web_monitoring", "db_monitoring"]].round(2).to_string(index=False))
print("\nRun status / issues:"); print(status_df.to_string(index=False) if len(status_df) else "none")

pd.set_option("display.width", 200)
print(summ.round(2).to_string(index=False))
print("\nRun status / issues:"); print(pd.DataFrame(status, columns=["run_id", "issue"]).to_string(index=False) if status else "none")
