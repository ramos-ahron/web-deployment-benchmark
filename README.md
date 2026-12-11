<div align="center">

# WordPress: native, one container, or two?

We served one WordPress site three ways on a small virtual machine
to measure what containers cost a real web application.

![Runs](https://img.shields.io/badge/runs-45-2d3142)
![Measured requests](https://img.shields.io/badge/measured%20requests-120%2C285-2d3142)
![Failed requests](https://img.shields.io/badge/failed%20requests-0-2e7d32)
![k6](https://img.shields.io/badge/k6-2.3.0-7d64ff)
![Docker](https://img.shields.io/badge/Docker-20.10-2496ed)
![WordPress](https://img.shields.io/badge/WordPress-6.9.11-21759b)
[![License: MIT](https://img.shields.io/badge/license-MIT-bf4520)](LICENSE)

[**Read the paper**](report/final/report.pdf) •
[Results](#results) •
[Method](#method) •
[Reproduce](#reproduce-it) •
[Raw data](results/README.md)

<img src="docs/diagrams/headline.svg" alt="Bar chart: native has the lowest p95 response time and the least CPU time per request" width="920">

</div>

## Highlights

- At 20 and 25 users, p95 response time was 35 to 55% higher in containers than natively.
- One container used 16% more web VM CPU time per request than native, and two used 19% more.
- All three kept p95 under 1 s at 25 users, and none did at 50.
- Splitting 2 CPUs and 3 GiB across two containers used more memory and was no faster than one.
- The web VM's CPU reached about 99% at 50 users, while the database and load generator stayed nearly idle.

## Table of contents

- [Why this study](#why-this-study)
- [The three deployments](#the-three-deployments)
- [Results](#results)
- [Discussion](#discussion)
- [Method](#method)
- [Threats to validity](#threats-to-validity)
- [Reproduce it](#reproduce-it)
- [Repository layout](#repository-layout)
- [Future work](#future-work)
- [Authors](#authors)
- [References](#references)

## Why this study

Containers are widely used to package web applications and are often described as having little overhead.
Much of that evidence comes from microbenchmarks.
We measured a complete multi-tier application, WordPress with a remote MariaDB server, under increasing load, with the application, data, database server and hardware held fixed.

| | Research question | Answer |
|---|---|---|
| **RQ1** | How does containerisation affect response time, throughput and sustainable load? | Answered for 10 to 50 users on one VM size |
| **RQ2** | How does it affect CPU, memory and start-up time? | CPU and memory answered, start-up time not measured |
| **RQ3** | When does horizontal scaling beat vertical scaling? | Not answered, we had no larger VMs |

## The three deployments

![Native Apache and PHP, one container, and two containers on the same web VM](docs/diagrams/deployments.svg)

| | Web tier | Limits |
|---|---|---|
| **Native** | Apache with mod_php (prefork) | none beyond the VM |
| **One container** | one container on port 80 | 2 CPUs, 3 GiB |
| **Two containers** | replicas on ports 8081 and 8082, equal weights | 1 CPU, 1.5 GiB each |

Only one deployment ran at a time.
The containers share one image with the same Apache and PHP package versions as the native install, and read the same WordPress files.

## Results

The charts label one container "Docker" and two containers "Multi".

### Response time

Latency rises slowly up to 25 users and sharply at 50.

<p align="center"><img src="docs/figures/p95.png" alt="p95 response time against concurrent users, log scale" width="620"></p>

| Users | Native | One container | Two containers |
|---:|---:|---:|---:|
| 10 | **224 ms** | 273 ms | 295 ms |
| 15 | **276 ms** | 339 ms | 362 ms |
| 20 | **341 ms** | 456 ms | 515 ms |
| 25 | **481 ms** | 670 ms | 712 ms |
| 50 | **2431 ms** | 3180 ms | 4480 ms |

<sub>p95, median of three runs.</sub>

<details>
<summary><b>Mean, median and p99 response times</b></summary>

<br>

All values are in milliseconds, averaged over three runs, given as native / one container / two containers.

| Users | Mean | Median | p99 |
|---:|---:|---:|---:|
| 10 | 160 / 177 / 224 | 135 / 150 / 188 | 322 / 417 / 599 |
| 15 | 168 / 197 / 271 | 144 / 166 / 229 | 379 / 509 / 785 |
| 20 | 190 / 234 / 247 | 166 / 201 / 206 | 565 / 700 / 845 |
| 25 | 232 / 305 / 325 | 194 / 247 / 261 | 711 / 1068 / 1115 |
| 50 | 1248 / 1734 / 2959 | 1156 / 1593 / 2698 | 2821 / 3678 / 8460 |

</details>

### Throughput

Up to 25 users, request rate is limited by the users' think time, and all three serve about 11 requests per second.
At 50 users the server is the limit, with 15.4 requests per second native, 13.4 in one container, 10.9 in two (12.8 without the disturbed run).

<p align="center"><img src="docs/figures/throughput.png" alt="Successful requests per second against concurrent users" width="620"></p>

### CPU

To compare cost per request, we estimated CPU demand from the mean VM CPU use $U$ and the request rate $X$ on 2 vCPUs:

$$D = \frac{2 \times U / 100}{X}$$

| CPU-seconds per request, 10 to 25 users | Mean | Min to max | Against native |
|---|---:|---:|---:|
| Native | **0.116** | 0.114 to 0.118 | |
| One container | 0.135 | 0.133 to 0.139 | +16% |
| Two containers | 0.138 | 0.134 to 0.144 | +19% |

<p align="center"><img src="docs/figures/webcpu.png" alt="Web VM CPU use against concurrent users" width="620"></p>

### Memory

The web VM used at most 1.1 GiB of about 3.9 GiB, and no container passed about 610 MiB of its limit.
Two containers needed roughly 200 MiB more than one.

<p align="center"><img src="docs/figures/webmem.png" alt="Web VM memory use against concurrent users" width="620"></p>

### Statistical significance

Native p95 was significantly lower than both containerised deployments at 20 and 25 users, with or without the disturbed runs.

<details>
<summary><b>Statistics: two-way ANOVA and Tukey HSD</b></summary>

<br>

Two-way ANOVA on log p95, deployment by users:

| Factor | F (all 45 runs) | p | F (42 undisturbed runs) | p |
|---|---:|---:|---:|---:|
| Deployment | 19.5 | < 0.001 | 131.6 | < 0.001 |
| Users | 144.0 | < 0.001 | 1871.0 | < 0.001 |
| Interaction | 0.9 | 0.567 | 3.2 | 0.010 |

- At 10 and 15 users the differences reach significance only without the disturbed runs, because those runs inflate the variance.
- At 50 users native differs from two containers (p = 0.047), and from one container only without the disturbed runs (p = 0.033).
- One and two containers do not differ at any level with all runs, and differ only at 50 users without the disturbed ones (p = 0.039).

With three repetitions per cell these tests are exploratory.
A difference that is not significant does not show that two deployments are equal.
The full tables are in the [paper](report/final/report.pdf).

</details>

### Disturbed runs

Three two-container runs were far slower than their repetitions.

| Run | p95 | Its two repetitions |
|---|---:|---:|
| 50 users, repetition 1 | 12.4 s | 3.9 s and 4.5 s |
| 15 users, repetition 1 | 919 ms | 348 ms and 362 ms |
| 10 users, repetition 2 | 632 ms | 283 ms and 295 ms |

From about 06:10 to 06:34 UTC on 8 December, the VM was busy with roughly one more core than the two containers accounted for, even in the idle minute between runs.

<p align="center"><img src="docs/figures/interference.png" alt="CPU cores busy on the web VM compared with both containers" width="620"></p>

> [!NOTE]
> We did not collect process-level data, so we cannot tell background work in the VM from contention on the host.
> All 45 runs stay in the primary analysis, and the analysis without these three is reported beside it.

## Discussion

### Response time and capacity

25 users was the highest tested load that met the target (p95 under 1 s, errors under 1%) in every deployment.
Containers added latency, but our load steps are too far apart to tell whether their real capacity differs.
All three saturate on web CPU, so a higher CPU cost per request means longer queues and lower peak throughput.

### Source of the extra CPU

We did not isolate it.
Port publishing sends traffic through Docker's network address translation, which Felter et al. identified as a source of overhead, so host networking is a natural next test.

### One container against two

Two replicas on one VM add no hardware.
Each is limited to one CPU and cannot use capacity the other leaves idle, which may explain part of the higher latency, though we did not test it.
This says nothing about horizontal scaling across more machines.

## Method

![Load generator, load balancer, web VM and database VM](docs/diagrams/testbed.svg)

| Role | vCPU / RAM / disk | Software |
|---|---|---|
| Load generator | 2 / 2 GB / 20 GB | k6 2.3.0 |
| Load balancer | 2 / 2 GB / 20 GB | Nginx 1.14.0 |
| Web | 2 / 4 GB / 40 GB | Apache 2.4.29, PHP 7.2.24 |
| Database | 2 / 2 GB / 20 GB | MariaDB 10.1.48 |

All machines run Ubuntu 18.04.5 on Cybera's Rapid Access Cloud.
The site is WordPress 6.9.11 with Twenty Twenty-Four, no plugins, 10,000 posts and 50,000 comments.

```mermaid
flowchart LR
    A["Check every URL<br/>returns 200"] --> B["Warm up<br/>2 minutes"]
    B --> C["Measure<br/>5 minutes"]
    C --> D["Pause<br/>60 seconds"]
    D -->|next shuffled load level| A
```

- Workload: each virtual user opens the home page, then three of 25 posts chosen at random, waiting 1 to 3 s after every request. Read-only, HTML only.
- Design: 3 deployments × 5 load levels (10, 15, 20, 25, 50 users) × 3 repetitions = 45 runs.
- Order: load levels shuffled with a fixed seed. Deployments ran in three blocks: native, one container, two containers.
- Metrics: response time (mean, median, p95, p99), successful requests per second, HTTP and application errors, CPU and memory sampled about once per second.
- Unit of analysis: one complete run, not one request.

## Threats to validity

| Threat | What it means |
|---|---|
| Run order | Deployments ran in separate time blocks, so cloud changes over time are mixed into the comparison |
| Interference | Three runs hit unexplained CPU activity, and smaller disturbances may have gone unnoticed |
| Sample size | Three repetitions give wide intervals and weak assumption checks |
| Unequal limits | Native could use the whole VM, and each replica had its own Apache worker limit |
| Workload | Read-only HTML for 25 posts favours caching |
| Scope | One VM size, one cloud, legacy software |
| Measurement | VM clocks were not independently verified, and the load balancer was not monitored |

## Reproduce it

To rebuild the tables, charts and paper from the saved data, with Python 3, NumPy, pandas, SciPy, Matplotlib and LaTeX, run:

```sh
python report/final/make_assets.py
cd report/final
pdflatex report.tex
pdflatex report.tex
```

To run the workload against your own WordPress site, list your published post IDs in `load-tests/post_ids.txt`, then run:

```sh
BASE_URL=http://your-server bash load-tests/run_test.sh smoke           # 1 user, 30 s
BASE_URL=http://your-server bash load-tests/run_test.sh native 2cpu 10 1  # one measured run
```

See [load-tests](load-tests/README.md) for every setting.

> [!IMPORTANT]
> The repository does not include the Nginx configuration, the two-replica compose file, the database dump, or the per-second monitoring files of the 45 final runs.
> Their monitoring summaries are in [`runs.csv`](report/final/data/runs.csv).

## Repository layout

```text
.
├── load-tests/    k6 workload, run script, run matrix
├── results/       k6 output and metadata, one folder per run
├── monitoring/    CPU and memory samplers
├── analysis/      per-run aggregation
├── docker/        container image and compose file
├── native/        native WordPress setup and dataset
├── nginx/         load balancer notes
├── infra/         VM and backup notes
├── report/        paper, LaTeX source, tables, figures
└── docs/          diagrams and charts used here
```

## Future work

- [ ] Interleave the deployments in one randomised schedule
- [ ] Collect at least ten repetitions
- [ ] Compare host and bridged networking
- [ ] Measure start-up time
- [ ] Add a write mix, restoring the database between runs
- [ ] Compare vertical with horizontal scaling across more than one web VM

## Authors

| Author | Work |
|---|---|
| Nathan Mangold | Original VMs and network access, native WordPress and MariaDB, dataset, database monitoring |
| Ahron Ramos | k6 workload, run script and matrix, the 45 measured runs, disturbed-run checks |
| Aaron Montesines | Monitoring and analysis scripts, load balancer, analysis |
| Adrian Co | Docker image, one and two container deployments, web and container monitoring |

## References

1. S. Soltesz, H. Pötzl, M. E. Fiuczynski, A. Bavier, and L. Peterson, "Container-based operating system virtualization: a scalable, high-performance alternative to hypervisors," *EuroSys*, 2007. [doi:10.1145/1272996.1273025](https://doi.org/10.1145/1272996.1273025)
2. W. Felter, A. Ferreira, R. Rajamony, and J. Rubio, "An updated performance comparison of virtual machines and Linux containers," *IEEE ISPASS*, 2015. [doi:10.1109/ISPASS.2015.7095802](https://doi.org/10.1109/ISPASS.2015.7095802)
3. R. Morabito, J. Kjällman, and M. Komu, "Hypervisors vs. lightweight virtualization: a performance comparison," *IEEE IC2E*, 2015. [doi:10.1109/IC2E.2015.74](https://doi.org/10.1109/IC2E.2015.74)

## License

Released under the [MIT License](LICENSE).
