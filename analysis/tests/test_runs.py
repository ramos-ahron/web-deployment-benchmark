"""Tests for runs.load_runs, through the same interface analyze.py uses."""
import gzip
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import pytest

from runs import load_runs

REPO = Path(__file__).resolve().parents[2]
RID = "native_2cpu_10users_rep1"
START = datetime(2026, 1, 1, tzinfo=timezone.utc)
META = dict(run_id=RID, deployment="native", resource_size="2cpu", users="10", repetition="1",
            workload="read-only-v2", duration="100s", k6_exit_code="0")


def points(seconds=100, phase="measure"):
    """One successful request every 10 s, from 0 to `seconds`."""
    for s in range(0, seconds + 1, 10):
        data = {"time": (START + timedelta(seconds=s)).isoformat(), "tags": {"phase": phase}}
        for metric, value in (("http_reqs", 1), ("http_req_duration", 100 + s), ("http_req_failed", 0)):
            yield {"type": "Point", "metric": metric, "data": {**data, "value": value}}


def make_run(results, rid=RID, raw=None, **meta):
    d = results / rid
    d.mkdir(parents=True)
    lines = {**META, "run_id": rid, **meta}
    (d / "metadata.txt").write_text("".join(f"{k}={v}\n" for k, v in lines.items() if v is not None))
    with gzip.open(d / "raw.json.gz", "wt") as f:
        f.writelines(json.dumps(p) + "\n" for p in (points() if raw is None else raw))
    return d


def make_monitoring(d, role, cpu):
    t0 = START.timestamp()
    rows = [dict(ts_epoch=t0 + s, cpu_pct=cpu, mem_used_mb=500, mem_used_pct=12.5) for s in range(101)]
    pd.DataFrame(rows).to_csv(d / f"{d.name}_{role}.csv", index=False)


@pytest.fixture
def results(tmp_path):
    (tmp_path / "results").mkdir()
    return tmp_path / "results"


def load(results, run_ids=(RID,), **columns):
    matrix = results.parent / "matrix.csv"
    pd.DataFrame({"run_id": list(run_ids), **columns}).to_csv(matrix, index=False)
    return load_runs(results, matrix)


def issues(status, action):
    return [s["issue"] for s in status if s["action"] == action]


def assert_excluded(results, reason):
    rows, status = load(results)
    assert rows == []
    [issue] = issues(status, "excluded")
    assert reason in issue


def test_complete_run_is_summarised(results):
    d = make_run(results)
    for role in ("web", "db", "load"):
        make_monitoring(d, role, cpu=40)
    [row], status = load(results)
    assert status == []
    assert (row["requests"], row["median_ms"], row["http_fail_pct"]) == (11, 150, 0)
    assert row["ok_rps"] == pytest.approx(0.11)
    assert (row["web_cpu_mean"], row["web_samples"], row["web_monitoring"]) == (40, 101, "available")


@pytest.mark.parametrize("meta, reason", [
    (dict(k6_exit_code="105"), "k6 exit code 105"),
    (dict(k6_exit_code=None), "k6 exit code -1"),
    (dict(status="aborted"), "metadata status=aborted"),
    (dict(users="ten"), "bad metadata"),
    (dict(duration="200s"), "truncated"),
])
def test_invalid_metadata_excludes_the_run(results, meta, reason):
    make_run(results, **meta)
    assert_excluded(results, reason)


@pytest.mark.parametrize("marker", ["ABORTED", "INVALID"])
def test_marker_file_excludes_the_run(results, marker):
    (make_run(results) / marker).touch()
    assert_excluded(results, "abort marker file present")


def test_missing_raw_data_excludes_the_run(results):
    (make_run(results) / "raw.json.gz").unlink()
    assert_excluded(results, "missing metadata.txt or raw.json.gz")


def test_truncated_raw_data_excludes_the_run(results):
    raw = make_run(results) / "raw.json.gz"
    raw.write_bytes(raw.read_bytes()[:-20])
    assert_excluded(results, "unreadable or truncated")


def test_run_without_measure_points_is_excluded(results):
    make_run(results, raw=points(phase="warmup"))
    assert_excluded(results, "no measure-phase points")


def test_run_outside_the_matrix_is_excluded(results):
    make_run(results)
    make_run(results, rid="native_10users_rep1")
    rows, status = load(results)
    assert [r["run_id"] for r in rows] == [RID]
    assert issues(status, "excluded") == ["not in run matrix (pilot or stray run)"]


def test_matrix_run_without_a_folder_is_reported_missing(results):
    rows, status = load(results)
    assert rows == []
    assert issues(status, "missing") == ["in run matrix but no results directory"]


def test_missing_matrix_stops_the_load(results):
    make_run(results)
    with pytest.raises(FileNotFoundError):
        load_runs(results, results.parent / "absent.csv")


def test_resource_size_falls_back_to_the_matrix(results):
    make_run(results, resource_size=None)
    [row], _ = load(results, resource_size=["4cpu"])
    assert row["resource_size"] == "4cpu"


def test_thresholds_exit_and_busy_database_are_kept_and_noted(results):
    d = make_run(results, k6_exit_code="99")
    make_monitoring(d, "db", cpu=95)
    [row], status = load(results)
    kept = " | ".join(issues(status, "kept"))
    assert row["k6_exit"] == 99
    assert "thresholds crossed" in kept
    assert "db VM CPU p95 95%" in kept
    assert "web monitoring unavailable" in kept


@pytest.mark.slow
def test_final_runs_reproduce_the_published_csv():
    rows, _ = load_runs(REPO / "results", REPO / "load-tests" / "run_matrix_final.csv")
    published = pd.read_csv(REPO / "report" / "final" / "data" / "runs.csv").set_index("run_id").sort_index()
    got = pd.DataFrame(rows).set_index("run_id").sort_index()
    columns = [c for c in published.columns if c != "meets_criterion"]  # added by analyze.py
    pd.testing.assert_frame_equal(got[columns], published[columns], check_dtype=False)
