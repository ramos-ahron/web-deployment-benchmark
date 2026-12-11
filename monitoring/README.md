# monitoring

Samplers that record CPU and memory about once per second on the load generator, web and database VMs.
The load balancer was not sampled.

| File | Purpose |
|---|---|
| `sampler.sh` | start, check or stop the samplers on the VM you are logged into |
| `collect.sh` | whole-VM CPU and memory from `/proc` |
| `collect_docker.sh` | per-container `docker stats`, coarser than the VM sampler |
| `split_continuous.py` | cut the continuous files into per-run files using each run's start and end times |
| `check_clocks.sh` | compare VM clocks |

```
bash monitoring/sampler.sh start web docker
bash monitoring/sampler.sh stop web
```

CPU percentages cover the whole VM, so 100% means both vCPUs, and they include steal time.
`docker stats` reports 100% per core.
