# WordPress: native, one container, or two?

We served the same WordPress site three ways on one 2 vCPU, 4 GB virtual machine and measured what each one costs.
45 runs, 120,285 measured requests, no failed requests.

![Three deployments on the same web VM: native Apache and PHP, one container, and two containers](docs/diagrams/deployments.svg)

## What we found

1. **Native was the fastest.** At 20 and 25 users, p95 response time was 35 to 55% higher in containers.
2. **Containers cost more CPU for the same work.** One container used 16% more web VM CPU time per request than native, and two used 19% more.
3. **Capacity looked the same at our load steps.** All three kept p95 under 1 s up to 25 users, and none did at 50.
4. **Splitting one container into two did not help.** The same 2 CPUs and 3 GiB, divided in half, gave no better latency or throughput and used about 200 MiB more memory.
5. **The web tier's CPU was the limit.** It reached about 99% at 50 users while the database stayed near or below 7% and the load generator below 6%.

| p95 response time (median of 3 runs) | Native | One container | Two containers |
|---|---:|---:|---:|
| 10 users | 224 ms | 273 ms | 295 ms |
| 15 users | 276 ms | 339 ms | 362 ms |
| 20 users | 341 ms | 456 ms | 515 ms |
| 25 users | 481 ms | 670 ms | 712 ms |
| 50 users | 2431 ms | 3180 ms | 4480 ms |

![p95 response time against concurrent users for the three deployments](docs/figures/p95.png)

In the charts, "Docker" means one container and "Multi" means two.

### Throughput

All three serve about 11 requests per second at 25 users, where the fixed think time sets the pace.
At 50 users they separate: 15.4 requests per second native, 13.4 in one container, and 10.9 in two (12.8 without one disturbed run).

![Successful requests per second against concurrent users](docs/figures/throughput.png)

### CPU and memory

| CPU-seconds per request, 10 to 25 users | Native | One container | Two containers |
|---|---:|---:|---:|
| Mean | 0.116 | 0.135 | 0.138 |

![Web VM CPU use against concurrent users](docs/figures/webcpu.png)

Memory never limited anything: the web VM peaked at 1.1 GiB of about 3.9 GiB.

![Web VM memory use against concurrent users](docs/figures/webmem.png)

## Something odd we caught

Three two-container runs were far slower than their repetitions.
For about 24 minutes the VM was busy with roughly one extra core that neither container accounted for, including in the idle gaps between runs.
We did not identify the cause.
All 45 runs stay in the main results, and the report also gives the analysis without these three.

![CPU cores busy on the web VM compared with the two containers](docs/figures/interference.png)

## How we measured

![Load generator, load balancer, web VM and database VM](docs/diagrams/testbed.svg)

- Every deployment used the same request path, files, database and Apache and PHP versions, one at a time.
- WordPress 6.9.11 with 10,000 posts and 50,000 comments, MariaDB 10.1.48, PHP 7.2.24, Ubuntu 18.04.
- k6 virtual users loaded the home page and three posts in a loop, with 1 to 3 s of think time, read-only.
- 10, 15, 20, 25 and 50 users, 3 repetitions each, 2 minutes warm-up and 5 minutes measured.
- CPU and memory were sampled about once per second.

## Limits of these results

- One VM size, one cloud, legacy software, and only three repetitions.
- Deployments ran in separate time blocks, so changes in the shared cloud are mixed into the comparison.
- The workload requests HTML for 25 posts only: no static files, searches, logins or writes.
- Two containers on one VM add no hardware, so this says nothing about horizontal scaling.
- Start-up time was not measured.

The full method, statistics and discussion are in the [report](report/final/report.pdf).

## Repository

| Folder | Contents |
|---|---|
| [`load-tests/`](load-tests/README.md) | k6 workload, run script and run matrix |
| [`results/`](results/README.md) | k6 output for every run |
| [`monitoring/`](monitoring/README.md) | CPU and memory samplers |
| [`analysis/`](analysis/README.md) | Per-run aggregation |
| [`report/`](report/README.md) | Final report and earlier drafts |
| [`docker/`](docker/README.md) | Container image and compose file |
| [`native/`](native/README.md) | Native WordPress setup and dataset |
| [`nginx/`](nginx/README.md) | Load balancer notes |
| [`infra/`](infra/README.md) | VM and backup notes |
| `docs/` | Diagrams and charts used on this page |

To rebuild the report's tables, charts and PDF, see [report/final](report/final/README.md).

## Authors

Nathan Mangold, Adrian Co, Ahron Ramos and Aaron Montesines.
