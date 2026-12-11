# load-tests

k6 workload and run procedure for the WordPress comparison.
The results of the 45 final runs are summarised in the [main README](../README.md).
`startup_time.sh` times how long each deployment takes to answer after a start; it has not been run on the web VM.

## What we ran

45 read-only runs on December 7 and 8: native, one container and two containers, at 10, 15, 20, 25 and 50 users, 3 repetitions each, 2 minutes of warm-up and 5 minutes measured.
Every run exited 0 with no failed requests.

## What a run does

Each virtual user loads the home page, then three posts picked at random from `post_ids.txt`, and waits 1 to 3 seconds after every request.
The default workload is read-only.

Before any load starts, the script turns every post ID into its permalink and checks that the home page and each post return a direct 200 with the expected WordPress `<body>` class (`home` or `postid-<ID>`).
If one does not, the test stops with k6 exit code 108 and a message naming the URL.

During the run, redirects are not followed.
Two kinds of failure are counted separately.
`http_req_failed` covers network errors and 4xx/5xx responses.
`app_check_failed` covers any other wrong response: a redirect, the wrong page, or a comment that was not saved.
k6 exits with 99 if either rate reaches 1% in the measured phase.

k6 requests the HTML only, not images, CSS or scripts.

## Warm-up and measurement

One set of users runs for `WARMUP` + `DURATION`.
Every request is tagged by the time it starts:

| `phase` tag | Meaning |
|---|---|
| setup | the URL checks before the load starts |
| warmup | first `WARMUP` of load, not reported |
| measure | the next `DURATION`, the only data to report |
| drain | requests that start after the window, while users finish their last iteration |

Report only the `{phase:measure}` entries of `summary.json`, or use `analysis/analyze.py`.
Do not use the `rate` field of `http_reqs{phase:measure}`: k6 divides by the whole test time.
Requests per second is the measured count divided by `DURATION`.

## Not comparable with the midterm pilot

The workload is now tagged `read-only-v2`.

- The pilot requested `/?p=ID`, which redirects, so each post view counted as two HTTP requests. Version 2 requests the permalink directly.
- The pilot ran warm-up and measurement as two scenarios. Warm-up users were still sending requests 6 to 21 seconds into the measured window (checked in the repetition 1 raw files). Version 2 has no overlap.

The pilot's script is commit `995a15e`.

## Settings

| Variable | Default | Meaning |
|---|---|---|
| BASE_URL | none, required | web VM or load balancer, for example `http://10.1.6.151` |
| WARMUP | 2m | warm-up length, as `30s`, `2m` or `1h` |
| DURATION | 5m | measurement length, same format |
| POST_IDS | `post_ids.txt` | comma-separated published post IDs |
| WRITES | 0 | `1` replaces about 10% of iterations with one comment (see below) |
| NOTES | empty | free text saved in `metadata.txt`, for example container limits |
| VUS | 1 | users, only for plain `k6 run`; the wrapper sets it |

## Setup on the load VM

Connect the Cybera VPN, log in to the load VM with your own key, and clone or update this repository.
The final runs sent all traffic to the load balancer at `http://10.1.6.151`.

## Smoke test

Run on the load VM from the repo root.
It uses 1 user for 30 seconds with no warm-up and never writes.

```
BASE_URL=http://10.1.6.151 bash load-tests/run_test.sh smoke
```

Output goes to `load-tests/smoke-output/`, which Git ignores and `analysis/` does not read.
It passes if the last line says `k6 exit 0` with more than 0 measured requests.

## Measured run

Take the next row of `run_matrix_final.csv`.
The arguments are deployment, resource size, users and repetition, and together they form the run ID.
Start it inside `tmux` so a dropped VPN connection does not kill it.

```
tmux new -s k6
BASE_URL=http://10.1.6.151 NOTES="native apache" bash load-tests/run_test.sh native 2cpu 10 1
```

This saves `results/native_2cpu_10users_rep1/` after about 7 minutes.

Checklist for every run:

1. Confirm that only the deployment under test is running and nobody is changing the web or database VM.
2. Confirm the monitoring samplers are running (below).
3. Check that `git status --short load-tests` prints nothing, so the recorded commit has no `-dirty` suffix.
4. Run the command.
5. Check for `k6 exit 0` on the last line.

The wrapper refuses to overwrite a run folder.
To repeat a failed run, first move its folder out of `results/` (for example to `~/failed-runs/`), because `analyze.py` includes every folder it finds there.

## Output

| File | Contents |
|---|---|
| `metadata.txt` | run ID, deployment, resource size, users, repetition, workload, warm-up and duration, UTC start and end, first and last measured sample, measured request count, target URL, Git commit, script checksum, k6 version, post IDs, exit code, notes |
| `summary.json` | k6 end-of-test summary |
| `raw.json.gz` | every data point with its tags |
| `k6.log` | console output, ignored by Git |

## Monitoring

The samplers run continuously on each VM and do not need the run ID while sampling.
`monitoring/split_continuous.py` later cuts their files into `results/<run_id>/<run_id>_<role>.csv` using `run_id`, `start_utc` and `end_utc` from `metadata.txt`.
That is how both outputs share one run ID.

On each VM before the first run (`web`, `db` or `load`):

```
bash monitoring/sampler.sh start web
```

The scripts are committed without the executable bit, and `sampler.sh` starts `collect.sh` directly, so run `chmod +x monitoring/*.sh` first on a fresh clone.

After the last run, use `stop` in place of `start`, copy the CSV files into the repo, and on a machine with pandas:

```
python monitoring/split_continuous.py web=mon_web_*.csv db=mon_db_*.csv load=mon_load_*.csv
python analysis/analyze.py results load-tests/run_matrix_final.csv
```

## Load balancer target

The balancer must send the site's own host name to WordPress, or WordPress redirects and the test stops during setup.

## Run matrix

`run_matrix_final.csv` is the schedule we ran: native, docker and multi at `2cpu`, with 10, 15, 20, 25 and 50 users and 3 repetitions, 45 runs.
Within each repetition the order is shuffled with seed 533.
The deployments ran in three consecutive blocks: native, docker, then multi.
To change the matrix, edit the lists at the top of `make_matrix.py` and run:

```
python load-tests/make_matrix.py
```

`run_matrix.csv` is the pilot's 18-run schedule and is kept as a record.

`analyze.py` does not group by resource size yet.
Add `resource_size` to its grouping before running more than one size, or the sizes are averaged together.

## Writes are not ready

Leave `WRITES` off for now.
The write path has not been run with version 2.
No restore step between runs has been set up or tested.
All users post from one IP address with one email, so WordPress's comment flood protection would likely reject many comments.
It also replaces 10% of iterations, which is under 3% of requests, so it is not a 90/10 request mix.
