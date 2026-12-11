# Final report

`report.pdf` is the compiled paper; `report.tex` is its editable source. It is 6 pages.

## Rebuild and verify

From the repository root, with Python 3, NumPy, pandas, SciPy (with `stats.tukey_hsd`) and Matplotlib installed:

```sh
python report/final/make_assets.py
cd report/final
pdflatex -interaction=nonstopmode -halt-on-error report.tex
pdflatex -interaction=nonstopmode -halt-on-error report.tex
```

Tectonic can also compile `report.tex` if available. The local `IEEEtran.cls` is included. Check the resulting page count and table/figure layout before submission.

The asset script validates all 45 unique deployment/load/repetition cells, the read-only workload, 2-CPU resource size, exit codes and recorded zero error rates. It checks request counts, mean, median, p95, p99 and successful throughput against measurement-tagged raw k6 durations. It does not regenerate the VM monitoring columns in `data/runs.csv`; `analysis/analyze.py` does, from the monitoring files in `results/`.

## Evidence and analysis

- Final matrix: `load-tests/run_matrix_final.csv` (relative to repository root).
- Final run evidence: `results/{native,docker,multi}_2cpu_*`, including metadata, summary and raw JSON. Older run names belong to the pilot and are excluded.
- Measurement script recorded in all final metadata: commit `e95b40a`; the script SHA-256 is also recorded per run.
- `data/runs.csv`: 45 per-run k6 and monitoring summaries used by this report.
- `data/interference.csv`: extracted VM/container CPU series used for the interference figure.
- `generated/`: tables generated from those inputs. `figures/`: generated PDF figures.
- Primary analysis retains every final run. The secondary, post-hoc sensitivity analysis excludes `multi_2cpu_50users_rep1`, `multi_2cpu_15users_rep1`, and `multi_2cpu_10users_rep2` (42 remaining).
- Graph bars show observed min/max, not confidence intervals. The latency table reports t-interval half-widths around the mean of three per-run p95s. ANOVA/Tukey results are exploratory because of few repetitions, blocked deployment order and post-hoc exclusions.
