# nginx

An Nginx 1.14.0 load balancer on its own VM sat in front of all three deployments, so every request took the same path.

- It passes the same `Host` header in every case. Without the site's own host name, WordPress redirects.
- For the two-container deployment it splits requests equally between ports 8081 and 8082.

The configuration file is not committed to this repository.
