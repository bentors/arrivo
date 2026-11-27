# 1. Modular Django monolith with a React SPA

Date: 2026-11-26. Status: accepted.

## Context

One part-time developer, zero budget, a product that must look real. The
domain splits naturally into accounts, stores, ingestion, orders, SLA,
alerts and integrations, but none of them needs to scale or deploy on its
own.

## Decision

One Django project with one app per domain area, Django REST Framework for
the API and Celery for background work. The dashboard is a separate React +
TypeScript SPA built with Vite, served as static files from the same origin.
TypeScript types are generated from the API's OpenAPI schema.

## Consequences

- One deployable backend, one database, simple local setup.
- App boundaries keep the code modular; extracting a service later stays
  possible but is not planned.
- Generated types make API changes visible as frontend type errors in CI.
