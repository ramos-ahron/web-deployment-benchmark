# docker

The single-container deployment: Apache and PHP 7.2 on Ubuntu 18.04, connected to the separate MariaDB VM.

- `Dockerfile`: the image, with the same Apache and PHP packages as the native install.
- `docker-compose.yml`: one container on port 80, limited to 2 CPUs and 3 GiB, with the WordPress files bind mounted from `./site`.
- `docker-compose.multi.yml`: two replicas of the same image on ports 8081 and 8082, each limited to 1 CPU and 1.5 GiB.
- `.env.example`: documents the database settings. Compose does not read it, the private `site/wp-config.php` holds them.

The web VM's kernel does not support swap limits, so the configured swap cap was not enforced.

[DEPLOYMENT.md](DEPLOYMENT.md) has the switching steps.
It was written for the midterm, so its addresses, comment count and notes about a missing proxy are out of date.
