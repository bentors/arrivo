# Arrivo

Order tracking and SLA alerts for small online stores.

Arrivo gives every order a timeline, measures each stage (payment to
shipping, shipping to delivery) against the service level the store
promises, and warns the merchant while there is still time to act. Built
for Brazilian stores: business days, national holidays, Nuvemshop and
Melhor Envio.

> **Status:** design approved, implementation starting. See the
> [architecture](docs/architecture.md) and the [database design](docs/database.md).

## Features (planned)

- Multi-tenant: organizations, stores, members and API keys, isolated by
  PostgreSQL Row Level Security on top of application-level scoping.
- Signed, idempotent event ingestion API (HMAC-SHA256) for stores with their
  own site.
- SLA per stage in business days, holiday aware.
- Email alerts for orders at risk or past their deadline.
- Dashboard: late orders, SLA met per period, average time per stage.
- Integrations: Nuvemshop (orders) and Melhor Envio (tracking).

## Stack

Django 5.2 · Django REST Framework · Celery · Redis · PostgreSQL 17 ·
React · TypeScript · Vite · TanStack Query · Docker Compose · Caddy ·
GitHub Actions

## Development

Prerequisites: Docker (with Compose) and `make`. Everything runs in
containers, so no local Python or Node install is needed, and no `.env` file
either: Compose has working defaults.

```bash
make up        # start db, redis, backend, worker, beat and frontend
make migrate   # apply migrations (runs as the database owner role)
docker compose run --rm backend python manage.py create_invite
```

Signup is invite-only: `create_invite` prints the invite link for the first
owner.

After pulling phase 1, run `docker compose down -v` once: the database now
has separate owner and app roles, created only on an empty volume.

- App: <http://localhost:5173>
- API docs: <http://localhost:8000/api/docs/>

`make seed` fills the dev database with fictional demo data (login
`demo@arrivo.local` / `demo-arrivo-123`, plus a read-only viewer login
`visitante@arrivo.invalid` / `arrivo-demo`; re-running recreates it).

Other targets: `make down`, `make logs`, `make migrate`, `make shell`.

```bash
make check     # lint, typecheck, tests and schema drift (what CI runs)
make schema    # after an API change: regenerate backend/openapi.yaml and
               # the frontend types in frontend/src/api/schema.d.ts
```

After a change to `frontend/package-lock.json`, refresh the node_modules
volume with `docker compose run --rm frontend npm ci` (the named volume does
not refresh on rebuild).

## Documentation

- [Architecture and design](docs/architecture.md)
- [Database design](docs/database.md)
- [Architecture decision records](docs/adr/)

## License

[MIT](LICENSE)
