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

## Documentation

- [Architecture and design](docs/architecture.md)
- [Database design](docs/database.md)
- [Architecture decision records](docs/adr/)

## License

[MIT](LICENSE)
