#!/usr/bin/env python3
"""Write run_matrix_final.csv. Edit the four lists once the team agrees, then run:
    python load-tests/make_matrix.py
Each repetition is a block holding every combination once, shuffled with a fixed seed.
"""
import csv
import random
from pathlib import Path

# PROPOSED values, not yet agreed by the team.
DEPLOYMENTS = ["native", "docker", "multi"]
RESOURCE_SIZES = ["2cpu"]
USERS = [10, 15, 20, 25, 50]
REPETITIONS = 3

rng = random.Random(533)
rows = []
for rep in range(1, REPETITIONS + 1):
    block = [(d, s, u) for d in DEPLOYMENTS for s in RESOURCE_SIZES for u in USERS]
    rng.shuffle(block)
    rows += [(d, s, u, rep) for d, s, u in block]

out = Path(__file__).with_name("run_matrix_final.csv")
with out.open("w", newline="") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow(["order", "run_id", "deployment", "resource_size", "users", "rep"])
    for i, (d, s, u, rep) in enumerate(rows, 1):
        w.writerow([i, f"{d}_{s}_{u}users_rep{rep}", d, s, u, rep])
print(f"{out.name}: {len(rows)} runs, about {len(rows) * 7 / 60:.1f} h of load (2 min warm-up + 5 min each)")
