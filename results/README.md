# results

One folder per run, named by run ID.

| Folders | What they are |
|---|---|
| `<deployment>_2cpu_<users>users_rep<n>` | the 45 final runs |
| `<deployment>_<users>users_rep<n>` | the 18 midterm pilot runs, not comparable with the final ones |

| File | Contents |
|---|---|
| `metadata.txt` | settings, UTC times, script commit and checksum, exit code |
| `summary.json` | k6 end-of-test summary |
| `raw.json.gz` | every k6 data point with its tags |
| `<run_id>_{web,db,load}.csv` | VM monitoring, committed for the pilot runs only |

Per-run monitoring summaries for the final runs are in [`report/final/data/runs.csv`](../report/final/data/runs.csv).
