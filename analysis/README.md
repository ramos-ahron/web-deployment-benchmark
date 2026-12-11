# analysis

`analyze.py` turns the run folders in `results/` into per-run summaries, figures and tables.
Run it from the repository root, with pandas, NumPy and Matplotlib installed:

```
python analysis/analyze.py results load-tests/run_matrix_final.csv
```

Output goes to `analysis/output/`.
It counts only requests tagged `phase=measure` and matches monitoring samples to the same time window.

The output for the 45 final runs is saved as [`report/final/data/runs.csv`](../report/final/data/runs.csv).
The report's statistics and charts come from [`report/final/make_assets.py`](../report/final/make_assets.py).
