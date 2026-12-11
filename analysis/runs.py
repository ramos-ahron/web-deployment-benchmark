"""Turn results/<run_id>/ folders into validated run records.

load_runs(results_dir, matrix_path) is the interface. It returns (rows, status):
  rows   one dict per usable run: k6 measure-phase results plus VM monitoring summaries
  status one dict {run_id, action, issue} per run that was excluded, missing or kept with a caveat

Each folder needs metadata.txt and raw.json.gz; <run_id>_{web,db,load}.csv are optional.
Only runs listed in the matrix are used. A missing matrix raises FileNotFoundError.
Only k6 points tagged phase=measure are used; the monitoring window is the first..last such point.
"""
import gzip, json, re, sys
from pathlib import Path
import numpy as np, pandas as pd

ROLES = ("web", "db", "load")
HOT = {"db": 80.0, "load": 70.0}   # flag if p95 of 1-s CPU samples exceeds this (%); load-generator limit 70% per the proposal
MON_STATS = ["samples", "coverage", "cpu_mean", "cpu_p95", "cpu_max", "mem_mean_mb", "mem_max_mb", "mem_mean_pct"]
MON_COLS = [f"{r}_{s}" for r in ROLES for s in MON_STATS]
COMPLETED_EXIT = {0, 99}      # 0 = clean, 99 = thresholds crossed (errors/latency under load): both are completed runs
ABORT_MARKERS = ("ABORTED", "INVALID")
ABORT_STATUS = {"aborted", "invalid", "incomplete"}
MIN_WINDOW_FRAC = 0.9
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


def load_runs(results_dir, matrix_path):
    rows, status = [], []
    def note(rid, action, issue): status.append(dict(run_id=rid, action=action, issue=issue))

    matrix = pd.read_csv(matrix_path)
    in_matrix = set(matrix.run_id)
    size_by_run = dict(zip(matrix.run_id, matrix.resource_size)) if "resource_size" in matrix.columns else {}

    for d in sorted(p for p in Path(results_dir).iterdir() if p.is_dir()):
        mp, rp = d / "metadata.txt", d / "raw.json.gz"
        if not (mp.exists() and rp.exists()):
            note(d.name, "excluded", "missing metadata.txt or raw.json.gz"); continue
        m = read_meta(mp); rid = m.get("run_id", d.name)
        if rid not in in_matrix:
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

    done = {r["run_id"] for r in rows}
    for rid in matrix.run_id:
        if rid not in done and not any(s["run_id"] == rid for s in status):
            note(rid, "missing", "in run matrix but no results directory")
    return rows, status
