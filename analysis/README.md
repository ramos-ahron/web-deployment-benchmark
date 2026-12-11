# analysis

`analyze.py` turns the run folders in `results/` into per-run summaries, figures and tables.
`runs.py` reads each folder and decides whether the run is used.
Run it from the repository root with [uv](https://docs.astral.sh/uv/), which installs the versions in `uv.lock`:

```
uv run python analysis/analyze.py
```

With no arguments it reads `results/` and the final run list, `load-tests/run_matrix_final.csv`.
Pass `[results_dir] [matrix]` to analyze something else, for example `results load-tests/run_matrix.csv` for the pilot.
It stops if the run list is missing.

Output goes to `analysis/output/`.
It counts only requests tagged `phase=measure` and matches monitoring samples to the same time window.

To run the tests:

```
uv run pytest
uv run pytest -m "not slow"
```

The slow test reads all 45 final runs and compares them with the published `runs.csv`.

The output for the 45 final runs is saved as [`report/final/data/runs.csv`](../report/final/data/runs.csv).
The report's statistics and charts come from [`report/final/make_assets.py`](../report/final/make_assets.py).
