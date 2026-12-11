# Final report

`report.pdf` is the compiled paper; `report.tex` is its editable source. The course limit is **12 pages**, including all sections. The project guidelines are the requirements; the two supplied past reports were used as examples of presentation, not as evidence for this experiment.

## Rebuild and verify

From the repository root, with Python 3, NumPy, pandas, SciPy (with `stats.tukey_hsd`) and Matplotlib installed:

```sh
python report/final/make_assets.py
cd report/final
pdflatex -interaction=nonstopmode -halt-on-error report.tex
pdflatex -interaction=nonstopmode -halt-on-error report.tex
```

Tectonic can also compile `report.tex` if available. The local `IEEEtran.cls` is included. Check the resulting page count and table/figure layout before submission.

The asset script validates all 45 unique deployment/load/repetition cells, the read-only workload, 2-CPU resource size, exit codes and recorded zero error rates. It checks request counts, mean, median, p95, p99 and successful throughput against measurement-tagged raw k6 durations. It does not independently regenerate the VM monitoring aggregates in `data/runs.csv`.

## Evidence and analysis

- Final matrix: `load-tests/run_matrix_final.csv` (relative to repository root).
- Final run evidence: `results/{native,docker,multi}_2cpu_*`, including metadata, summary and raw JSON. Older run names belong to the pilot and are excluded.
- Measurement script recorded in all final metadata: commit `e95b40a`; the script SHA-256 is also recorded per run.
- `data/runs.csv`: 45 per-run k6 and monitoring summaries used by this report.
- `data/interference.csv`: extracted VM/container CPU series used for the interference figure.
- `generated/`: tables generated from those inputs. `figures/`: generated PDF figures.
- Primary analysis retains every final run. The secondary, post-hoc sensitivity analysis excludes `multi_2cpu_50users_rep1`, `multi_2cpu_15users_rep1`, and `multi_2cpu_10users_rep2` (42 remaining).
- Graph bars show observed min/max, not confidence intervals. The latency table reports t-interval half-widths around the mean of three per-run p95s. ANOVA/Tukey results are exploratory because of few repetitions, blocked deployment order and post-hoc exclusions.

## Team checks before submission

- Each author should confirm their contribution line; the original draft explicitly requested this. Nathan's line now distinguishes the original VMs he provisioned from the new web/LB machines hosted by teammates. No new work is claimed for any author.
- Verify the final runtime software/theme configuration against Adrian's and Aaron's retained outputs; older `infra/` and `nginx/` documentation describes the midterm and is not a final deployment manifest.
- Preserve and, where feasible, commit the final sanitized Nginx configuration, two-replica Compose file, and source monitoring/log files used to derive the report's monitoring summaries. Do not commit passwords, private keys, `wp-config.php`, or database backups.
- `load-tests/startup_time.sh` exists, but no startup measurements were supplied with this report revision. The paper correctly marks startup time and vertical-versus-horizontal scaling as unanswered. Add results only if actual repeatable measurements become available.

The revised paper includes the required opening repository link, abstract, introduction/research questions, related work, methodology, statistical results, conclusions/future work, individual contributions and references. It distinguishes the highest tested passing load (25 users) from an unmeasured exact capacity threshold, and unexplained VM CPU activity from an identified interfering process.
