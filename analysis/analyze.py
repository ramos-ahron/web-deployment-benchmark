#!/usr/bin/env python3
"""Aggregate k6 + monitoring data and make figures/tables.
usage (repo root): uv run python analysis/analyze.py [results_dir=results] [matrix=load-tests/run_matrix_final.csv]
needs: pandas numpy matplotlib

Reading and validating the run folders is in runs.py.
"""
import re, sys
from pathlib import Path
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from runs import MON_COLS, ROLES, load_runs

RES = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
MATRIX = Path(sys.argv[2] if len(sys.argv) > 2 else "load-tests/run_matrix_final.csv")
OUT = Path("analysis/output"); OUT.mkdir(parents=True, exist_ok=True)
SLA_P95_MS, SLA_ERR_PCT = 1000.0, 1.0   # proposal: "max sustainable RPS" criterion = p95 < 1 s and error rate < 1%
GROUP = ["workload", "deployment", "resource_size", "users"]


def ci95(s):
    """Half-width of the 95% t-interval across repetitions (NaN if n < 2)."""
    s = s.dropna(); n = len(s)
    if n < 2: return float("nan")
    try:
        from scipy.stats import t; tc = t.ppf(0.975, n - 1)
    except Exception:
        tc = {1: 12.71, 2: 4.30, 3: 3.18, 4: 2.78, 5: 2.57, 6: 2.45, 7: 2.36, 8: 2.31, 9: 2.26}.get(n - 1, 1.96)
    return float(tc * s.std(ddof=1) / np.sqrt(n))

try:
    rows, status = load_runs(RES, MATRIX)
except FileNotFoundError as e:
    sys.exit(f"{e.filename} not found. Run from the repository root, or pass [results_dir] [matrix].")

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
