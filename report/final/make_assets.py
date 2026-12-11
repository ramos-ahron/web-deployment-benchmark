#!/usr/bin/env python3
"""Build the figures, tables and quoted numbers of the final report.

usage (repo root): uv run python report/final/make_assets.py
Inputs: report/final/data/runs.csv (output of analysis/analyze.py), results/*_2cpu_*/ (raw k6 data),
report/final/data/interference.csv (5 s CPU samples around the disturbed runs).
"""
import gzip
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).parent
ROOT = HERE.parents[1]
FIG, GEN = HERE / "figures", HERE / "generated"
FIG.mkdir(exist_ok=True)
GEN.mkdir(exist_ok=True)

DEPS = ["native", "docker", "multi"]
NAMES = {"native": "Native", "docker": "Docker", "multi": "Multi"}
STYLE = {"native": ("#0072B2", "o", "-"), "docker": ("#D55E00", "s", "--"), "multi": ("#009E73", "^", "-.")}
LEVELS = [10, 15, 20, 25, 50]
DISTURBED = ["multi_2cpu_50users_rep1", "multi_2cpu_15users_rep1", "multi_2cpu_10users_rep2"]

runs = pd.read_csv(HERE / "data" / "runs.csv")
expected = {(d, u, r) for d in DEPS for u in LEVELS for r in (1, 2, 3)}
assert len(runs) == 45 and runs.run_id.is_unique
assert set(zip(runs.deployment, runs.users, runs.rep)) == expected
assert (runs.resource_size == "2cpu").all() and (runs.workload == "read-only-v2").all()
assert (runs.k6_exit == 0).all()
assert (runs.http_fail_pct == 0).all() and (runs.app_fail_pct == 0).all()

# runs.csv must agree with the raw k6 data in the repository
for r in runs.itertuples():
    with gzip.open(ROOT / "results" / r.run_id / "raw.json.gz", "rt") as f:
        d = [p["data"]["value"] for p in map(json.loads, f)
             if p["type"] == "Point" and p["metric"] == "http_req_duration" and p["data"]["tags"].get("phase") == "measure"]
    assert len(d) == r.requests, r.run_id
    for observed, saved in ((np.mean(d), r.mean_ms), (np.median(d), r.median_ms),
                            (np.percentile(d, 95), r.p95_ms), (np.percentile(d, 99), r.p99_ms)):
        assert np.isclose(observed, saved, rtol=1e-8, atol=1e-6), r.run_id
    assert np.isclose(len(d) / 300, r.ok_rps), r.run_id


def cell(df, dep, users, col):
    return df[(df.deployment == dep) & (df.users == users)][col].to_numpy()


def ci95(v):
    return stats.t.ppf(0.975, len(v) - 1) * v.std(ddof=1) / np.sqrt(len(v))


def table(name, spec, head, rows):
    body = "\n".join(" & ".join(r) + r" \\" for r in rows)
    (GEN / f"{name}.tex").write_text(
        f"\\begin{{tabular}}{{{spec}}}\n\\toprule\n{head} \\\\\n\\midrule\n{body}\n\\bottomrule\n\\end{{tabular}}\n",
        encoding="utf-8")


def write_rows(name, spec, head, fn):
    lines = []
    for u in LEVELS:
        for i, dep in enumerate(DEPS):
            lines.append(" & ".join([str(u) if i == 0 else "", NAMES[dep]] + fn(dep, u)) + r" \\")
        if u != LEVELS[-1]:
            lines.append(r"\addlinespace[2pt]")
    (GEN / f"{name}.tex").write_text(
        f"\\begin{{tabular}}{{{spec}}}\n\\toprule\n{head} \\\\\n\\midrule\n" + "\n".join(lines)
        + "\n\\bottomrule\n\\end{tabular}\n", encoding="utf-8")


def latency(dep, u):
    p = cell(runs, dep, u, "p95_ms")
    return [f"{cell(runs, dep, u, 'mean_ms').mean():.0f}", f"{cell(runs, dep, u, 'median_ms').mean():.0f}",
            f"{p.mean():.0f}", f"{np.median(p):.0f}", f"{p.std(ddof=1):.0f}",
            f"{p.min():.0f}--{p.max():.0f}", f"$\\pm${ci95(p):.0f}", f"{cell(runs, dep, u, 'p99_ms').mean():.0f}"]


write_rows("latency", "rlrrrrrrrr",
           r"Users & Deploy. & Mean & Median & p95 mean & p95 median & p95 SD & p95 min--max & p95 CI half-width & p99",
           latency)


def resources(dep, u):
    m = lambda c: cell(runs, dep, u, c).mean()
    return [f"{m('ok_rps'):.2f}", f"{m('web_cpu_mean'):.1f}", f"{m('web_mem_mean_mb'):.0f}",
            f"{m('db_cpu_mean'):.1f}", f"{m('load_cpu_mean'):.1f}"]


write_rows("resources", "rlrrrrr", r"Users & Deploy. & Req/s & Web CPU \% & Web MiB & DB CPU \% & Load CPU \%", resources)


# ---- two-way ANOVA (type II sums of squares, valid for balanced and unbalanced data) ----
def design(df, terms):
    cols = [np.ones(len(df))]
    d = [(df.deployment == k).to_numpy(float) for k in DEPS[1:]]
    u = [(df.users == k).to_numpy(float) for k in LEVELS[1:]]
    if "d" in terms:
        cols += d
    if "u" in terms:
        cols += u
    if "x" in terms:
        cols += [a * b for a in d for b in u]
    return np.column_stack(cols)


def rss(df, y, terms):
    X = design(df, terms)
    beta = np.linalg.lstsq(X, y, rcond=None)[0]
    return float(((y - X @ beta) ** 2).sum()), np.linalg.matrix_rank(X)


def anova(df, col, log):
    y = df[col].to_numpy(float)
    y = np.log(y) if log else y
    full, p = rss(df, y, "dux")
    dfe = len(df) - p
    out = {}
    for label, small, big in (("Deployment", "u", "du"), ("Users", "d", "du"), ("Interaction", "du", "dux")):
        (a, pa), (b, pb) = rss(df, y, small), rss(df, y, big)
        F = ((a - b) / (pb - pa)) / (full / dfe)
        out[label] = (pb - pa, dfe, F, stats.f.sf(F, pb - pa, dfe), (a - b) / (a - b + full))
    return out


def fmt_p(p):
    return r"$<$0.001" if p < 0.001 else f"{p:.3f}"


clean = runs[~runs.run_id.isin(DISTURBED)]
rows = []
for label, col, log in (("log p95", "p95_ms", True), ("log mean", "mean_ms", True),
                        ("Req/s", "ok_rps", False), ("Web CPU", "web_cpu_mean", False)):
    a, b = anova(runs, col, log), anova(clean, col, log)
    for term in ("Deployment", "Users", "Interaction"):
        d1, d2, F, p, eta = a[term]
        _, d2b, Fb, pb, _ = b[term]
        rows.append([label if term == "Deployment" else "", term, f"{d1}, {d2}", f"{F:.1f}", fmt_p(p), f"{eta:.2f}",
                     f"{Fb:.1f}", fmt_p(pb)])
table("anova", "llrrrrrr",
      r" & & \multicolumn{4}{c}{All 45 runs} & \multicolumn{2}{c}{Without 3 disturbed} \\ "
      r"Response & Factor & df & $F$ & $p$ & $\eta_p^2$ & $F$ & $p$", rows)

# ---- Tukey HSD at each load level, on log p95 ----
rows = []
for u in LEVELS:
    res = {}
    for tag, df in (("all", runs), ("clean", clean)):
        res[tag] = stats.tukey_hsd(*[np.log(cell(df, dep, u, "p95_ms")) for dep in DEPS]).pvalue
    for i, j, label in ((0, 1, "Native vs Docker"), (0, 2, "Native vs Multi"), (1, 2, "Docker vs Multi")):
        a, b = DEPS[i], DEPS[j]
        ratio = np.exp(np.log(cell(runs, b, u, "p95_ms")).mean() - np.log(cell(runs, a, u, "p95_ms")).mean())
        rows.append([str(u) if i == 0 and j == 1 else "", label, f"{ratio:.2f}",
                     fmt_p(res["all"][i, j]), fmt_p(res["clean"][i, j])])
table("tukey", "rlrrr", r"Users & Pair (A vs B) & p95 B/A & $p$ (all) & $p$ (clean)", rows)

# ---- CPU time per request, normal runs below saturation ----
normal = clean[clean.users < 50]
per_req = 2 * normal.web_cpu_mean / 100 / (normal.requests / 300)
rows = [[NAMES[d], str((normal.deployment == d).sum()), f"{per_req[normal.deployment == d].mean():.3f}",
         f"{per_req[normal.deployment == d].min():.3f}--{per_req[normal.deployment == d].max():.3f}"] for d in DEPS]
table("cputime", "lrrr", r"Deploy. & Runs & Mean (CPU-s) & Min--max", rows)


# ---- figures ----
plt.rcParams.update({"font.size": 8, "font.family": "serif", "axes.grid": True, "grid.alpha": 0.3,
                     "legend.frameon": False, "pdf.fonttype": 42})


def line_figure(name, col, ylabel, log=False, ymax=None):
    fig, ax = plt.subplots(figsize=(3.45, 2.3), layout="constrained")
    for k, dep in enumerate(DEPS):
        color, marker, ls = STYLE[dep]
        x = np.array(LEVELS) + (k - 1) * 0.6
        v = [cell(runs, dep, u, col) for u in LEVELS]
        med = np.array([np.median(a) for a in v])
        err = [med - [a.min() for a in v], [a.max() for a in v] - med]
        ax.errorbar(x, med, yerr=err, color=color, marker=marker, ls=ls, ms=4, lw=1.2, capsize=2, label=NAMES[dep])
    if log:
        ax.set_yscale("log")
        ax.set_yticks([200, 500, 1000, 2000, 5000, 10000], ["200", "500", "1000", "2000", "5000", "10000"])
        ax.minorticks_off()
    else:
        ax.set_ylim(0, ymax)
    ax.set_xticks(LEVELS)
    ax.set_xlabel("Concurrent users")
    ax.set_ylabel(ylabel)
    ax.legend()
    fig.savefig(FIG / f"{name}.pdf")
    plt.close(fig)


line_figure("p95", "p95_ms", "p95 (ms, log scale)", log=True)
line_figure("throughput", "ok_rps", "Requests/s", ymax=18)
line_figure("webcpu", "web_cpu_mean", "Web VM CPU (%)", ymax=108)
line_figure("webmem", "web_mem_mean_mb", "Web VM memory used (MiB)", ymax=1150)

t = pd.read_csv(HERE / "data" / "interference.csv", parse_dates=["utc"])
fig, ax = plt.subplots(figsize=(3.45, 2.2), layout="constrained")
ax.plot(t.utc, t.vm_cores, color="#000000", lw=0.9, label="Whole VM")
ax.plot(t.utc, t.container_cores, color="#009E73", lw=0.9, ls="--", label="Both containers")
ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%H:%M"))
ax.xaxis.set_major_locator(matplotlib.dates.MinuteLocator(byminute=[5, 15, 25, 35]))
ax.set_xlabel("Time (UTC, 8 December)")
ax.set_ylabel("CPU cores busy")
ax.set_ylim(0, 2.6)
ax.legend(ncol=2, loc="upper left")
fig.savefig(FIG / "interference.pdf")
plt.close(fig)

# numbers quoted in the text, printed so they can be checked against report.tex
print("per-request CPU-s:", per_req.groupby(normal.deployment).mean().round(3).to_dict())
for col, log in (("p95_ms", True), ("mean_ms", True), ("ok_rps", False), ("web_cpu_mean", False)):
    print(col, {k: (round(v[2], 1), round(v[3], 4)) for k, v in anova(runs, col, log).items()},
          "clean", {k: (round(v[2], 1), round(v[3], 4)) for k, v in anova(clean, col, log).items()})
print((GEN / "tukey.tex").read_text())
print((GEN / "latency.tex").read_text())
print((GEN / "resources.tex").read_text())
print("db p-mean max", runs.db_cpu_mean.max().round(1), "load mean max", runs.load_cpu_mean.max().round(1),
      "web mem max MB", runs.web_mem_max_mb.max())
