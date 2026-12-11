# native

WordPress installed directly on the web VM with Apache and mod_php.
This was the fastest of the three deployments.

The final dataset holds 10,000 published posts and 50,000 comments (49,999 approved, 1 pending), 4 to 6 on every post.
The site uses Twenty Twenty-Four with no active plugins.

- [Installation and configuration](setup.md)
- [Dataset composition](dataset.md), written before the comments were added
- [Environment inventory](../infra/vm-inventory.md)

| Command | Run on | Purpose |
|---|---|---|
| `bash native/verify-web.sh` | web VM | inspect the native install |
| `bash native/check-from-load.sh` | load VM | check HTTP connectivity |
| `bash native/seed-posts.sh` | web VM | seed a fresh one-post install |

Do not seed the existing site again.
The helper scripts were written after the manual setup and syntax-checked only.
