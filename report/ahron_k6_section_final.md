## k6 workload and test execution (Ahron)

### Workload

Each virtual user opens the home page, then three posts chosen at random from a fixed list of 25 post IDs.
The IDs come from five points across the 10,000-post dataset, so the test does not hit only the newest posts.
After every request the user waits a random 1 to 3 seconds.
k6 requests the HTML only and does not download images, CSS or scripts.

Before any load starts, the script looks up each post's permalink and stops the test unless the home page and every post return status 200 directly with the expected page.
During the test the script requests permalinks and does not follow redirects.

We count two kinds of failure separately.
An HTTP failure is a network error or a 4xx or 5xx response.
An application-check failure is any other wrong response, such as a redirect or the wrong page.

The workload is read-only.
The script has an optional comment-writing path, but we did not use it, because we had no tested way to restore the database between runs.

### Changes since the midterm pilot

The pilot requested posts as `/?p=ID`, which redirects, so each post view counted as two requests.
It also ran warm-up and measurement as separate sets of users, and warm-up users were still sending requests 6 to 21 seconds into the measured window (checked in the repetition 1 raw data).
The final script fixes both.
The final campaign also used a different web VM and sent all traffic through a load balancer.
For these reasons the pilot and final results should not be compared directly or plotted together.

### Test environment

k6 v2.3.0 ran on `seng533-load`, a separate VM with 2 vCPUs and 2 GB RAM, started from a tmux session over the course VPN.
All requests went to an Nginx load balancer at 10.1.6.151, which forwarded them to the web VM (2 vCPUs, 3.9 GiB RAM, 4 GiB swap).
All deployments used the same separate database VM.

We compared three deployments on the same web VM, one at a time.

| Deployment | Web tier | Limits |
|---|---|---|
| Native | Apache on the host | none beyond the VM |
| Docker | one container | 2 CPUs, 3 GiB RAM |
| Multi-container | two containers, equal load-balancer weights | 1 CPU and 1.5 GiB RAM each |

The VM kernel does not support swap limits, so the containers' swap was not capped.

During the measured windows the load VM's CPU averaged 3.7%, and the highest average for any single run was 5.7%.
Single one-second samples reached 52%, but 99% were at or below 7.4%.
We therefore found no sign that the load generator limited the results.

### Test procedure

We ran each deployment at 10, 15, 20, 25 and 50 users with three repetitions, which is 45 runs.
Each run had a 2-minute warm-up followed by a 5-minute measurement with the same users.
Only requests that started in the measurement window are reported.
The order of load levels was shuffled with a fixed seed (533), and there was a 60-second pause between runs.

Each run has a unique ID such as `multi_2cpu_25users_rep1` and saves k6's summary, the raw data points and a metadata file with the settings, UTC start and end times and script commit.
One-second CPU and memory samplers ran on the web, database and load VMs, with per-container statistics for the two container deployments.
The load balancer VM was not sampled.
The samples are matched to runs by timestamp.

All 45 runs completed with no failed requests and no failed application checks in the measured windows.
All used the same script (commit `e95b40a`).

### Anomaly and limitations

Three multi-container runs between 06:09 and 06:34 UTC on December 8 were slower than their other repetitions.

| Run | Median / p95 response time | Other repetitions (median) |
|---|---|---|
| 50 users, repetition 1 | 4647 / 12445 ms | 1651 and 1797 ms |
| 15 users, repetition 1 | 346 / 919 ms | 169 and 172 ms |
| 10 users, repetition 2 | 251 / 631 ms | 156 and 158 ms |

The load balancer log showed no errors and an even split of requests, but one replica was at times much slower than the other.
Neither container restarted or was killed for running out of memory.
Web VM CPU was also much higher in two of these runs than in the other repetitions at the same load: 77% against 32 to 33% at 10 users, and 89% against 45 to 47% at 15 users.
At 50 users the web VM CPU was near 100% in all three repetitions, so it does not separate the slow run.
Database VM CPU in the two lighter runs was in line with the other repetitions.
The web VM monitoring and container statistics, checked afterwards, show that something outside the two containers was using CPU.
In the idle minute after each of these three runs, the VM still had about 0.9 to 1.1 of its 2 CPUs busy while both containers were idle, compared with about 0.06 after the other multi-container runs.
The extra use lasted from about 06:10 to 06:34 UTC.
We did not identify the process.
We kept all three runs rather than rerunning them, and note where they affect the results.

Other limitations:

- The three deployments ran in consecutive blocks (native, then Docker, then multi-container), so differences between deployments are mixed with any change in the shared cloud environment over time.
- The native deployment had no resource limits, while the containers did.
- Each replica has its own Apache worker limit, so the multi-container deployment could accept more simultaneous requests than the single container.
- Both replicas shared one VM, so the multi-container test splits the same resources and does not add capacity.
- The workload has no writes.

### Results

All three deployments kept p95 response time under 1 s, with no failed requests, in every run up to 25 users.
No run at 50 users met that target, and mean web VM CPU there was close to 100%.

| Mean of 3 repetitions | Native | Docker | Multi-container |
|---|---|---|---|
| p95 at 25 users | 474 ms | 669 ms | 737 ms |
| p95 at 50 users | 2343 ms | 3109 ms | 6953 ms |
| Requests per second at 50 users | 15.4 | 13.4 | 10.9 |

The multi-container means at 50 users are strongly affected by the slow first repetition (p95 12447 ms, against 3931 and 4480 ms).
The median of the three is 4480 ms, and multi-container is still the slowest deployment at 50 users without the disturbed run.

[Aaron's figures and full analysis go here.]
