# 2. Shared-schema tenancy enforced by PostgreSQL Row Level Security

Date: 2026-11-26. Status: accepted.

## Context

Arrivo serves many organizations from one database. A leak between
organizations is the worst failure the product can have. Options considered:
shared tables filtered by the application only, shared tables plus RLS, and
one schema per tenant (django-tenants).

## Decision

Shared tables with an `organization_id` column, filtered twice:

1. by the application, through managers that refuse to query without an
   active organization;
2. by PostgreSQL RLS policies keyed on `app.current_org`, set with
   `SET LOCAL` in each request and task transaction.

The runtime database role does not own the tables and has no `BYPASSRLS`;
tables use `FORCE ROW LEVEL SECURITY`.

## Consequences

- A missing filter in code returns nothing instead of another tenant's data.
- One set of migrations; cross-store metrics stay simple queries.
- Every request and Celery task must set the tenant context, and tests must
  prove isolation against a real PostgreSQL.
- Schema per tenant was rejected: migrations run once per tenant and
  aggregate queries get harder, for isolation RLS already gives.
