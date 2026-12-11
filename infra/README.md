# infra

The final testbed had four VMs of 2 vCPUs each.

| Role | RAM / disk | Software |
|---|---|---|
| Load generator | 2 GB / 20 GB | k6 2.3.0 |
| Load balancer | 2 GB / 20 GB | Nginx 1.14.0 |
| Web | 4 GB / 40 GB | Apache 2.4.29, PHP 7.2.24 |
| Database | 2 GB / 20 GB | MariaDB 10.1.48 |

All run Ubuntu 18.04.5.
The web VM and load balancer were added after the midterm in a second project quota.

These notes record the earlier midterm setup and its addresses:

- [VM inventory](vm-inventory.md)
- [Backup inventory and recovery](backups.md)
- [Deployment handoff](handoff.md)

Credentials, private keys, application archives and database dumps stay outside this repository.
