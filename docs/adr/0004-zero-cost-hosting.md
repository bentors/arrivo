# 4. Zero-cost hosting on Oracle Cloud Always Free

Date: 2026-11-26. Status: accepted.

## Context

The project must run publicly at no cost. It needs an always-on process to
receive webhooks and a Celery worker and scheduler. Free PaaS tiers sleep
(losing webhooks) and rarely run background workers.

## Decision

One Oracle Cloud Always Free Ampere A1 (ARM) VM running the production
Docker Compose stack: Caddy (HTTPS via Let's Encrypt), Django, Celery,
PostgreSQL and Redis. Domain from DuckDNS. Images built for `linux/arm64` in
GitHub Actions and stored in GHCR. Daily `pg_dump` to OCI Object Storage.

## Consequences

- No monthly cost; the developer maintains the VM.
- Risks: card required at signup, occasional ARM capacity shortages, idle
  instance reclamation. Fallback: local `docker compose up` and a recorded
  demo.
- Moving to a managed cloud later needs no code change, since everything
  already runs in containers.
