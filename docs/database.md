# Arrivo: database design

PostgreSQL 17. This document is the source of truth for tables, keys,
constraints, indexes and Row Level Security. The domain reasoning behind it is
in [architecture.md](architecture.md).

## Conventions

- **Primary keys.** `uuid` (v4) for rows whose id appears in URLs or API keys
  and is low volume: users, organizations, stores, API keys, invites.
  `bigint` identity for high-volume rows: events, orders, clocks,
  notifications.
- **Tenant column.** Every tenant-owned table has `organization_id uuid not
  null`, copied from the parent row on insert (never sent by the client). It
  exists so RLS policies need no joins.
- **Tenant consistency.** Child tables reference their parent with a
  composite foreign key `(parent_id, organization_id) → parent(id,
  organization_id)`, added in a `RunSQL` migration. This makes it impossible
  for a row to point at a parent in another organization.
- **Enums** are `text` columns with a `CHECK` constraint (Django
  `TextChoices`), not PostgreSQL enum types, so adding a value is a cheap
  migration.
- **Time.** All timestamps are `timestamptz`. Business-day math uses the
  store's `timezone`.
- **Table names** follow Django's `<app>_<model>` default.

## Entity diagram

```mermaid
erDiagram
    accounts_user ||--o{ accounts_membership : has
    accounts_organization ||--o{ accounts_membership : has
    accounts_organization ||--o{ accounts_invite : issues
    accounts_organization ||--o{ stores_store : owns
    stores_store ||--o{ stores_apikey : has
    stores_store ||--o{ ingestion_inboundevent : receives
    stores_store ||--o{ orders_order : has
    stores_store ||--o{ sla_slapolicy : defines
    stores_store ||--o{ sla_storedayoff : defines
    stores_store ||--o| alerts_alertsetting : has
    stores_store ||--o{ integrations_connection : has
    orders_order ||--o{ orders_orderevent : timeline
    orders_order ||--o{ sla_stageclock : measures
    orders_order ||--o{ alerts_notification : triggers
    ingestion_inboundevent ||--o{ orders_orderevent : produces

    accounts_user {
        uuid id PK
        text email UK "lowercased on save"
        text password
        bool is_active
        bool is_superuser
        timestamptz date_joined
    }
    accounts_organization {
        uuid id PK
        text name
        timestamptz created_at
    }
    accounts_membership {
        bigint id PK
        uuid user_id FK
        uuid organization_id FK
        text role "owner | member | viewer"
        timestamptz created_at
    }
    accounts_invite {
        uuid id PK
        bytea token_hash UK
        uuid organization_id FK "null = new organization"
        text role
        uuid created_by_id FK
        timestamptz expires_at
        timestamptz used_at "nullable"
        uuid used_by_id FK "nullable"
    }
    stores_store {
        uuid id PK
        uuid organization_id FK
        text name
        text timezone "default America/Sao_Paulo"
        timestamptz created_at
    }
    stores_apikey {
        uuid id PK
        uuid organization_id FK
        uuid store_id FK
        text key_id UK "public, sent in header"
        bytea secret_encrypted "Fernet"
        text label
        timestamptz created_at
        timestamptz last_used_at "nullable"
        timestamptz revoked_at "nullable"
    }
    ingestion_inboundevent {
        bigint id PK
        uuid organization_id FK
        uuid store_id FK
        text source "api | nuvemshop | melhorenvio"
        text external_event_id
        text event_type "blank when rejected"
        timestamptz occurred_at "null when rejected"
        jsonb payload "sanitized, allowlisted fields only"
        text status "pending | processed | rejected"
        text error "nullable"
        timestamptz received_at
        timestamptz processed_at "nullable"
    }
    orders_order {
        bigint id PK
        uuid organization_id FK
        uuid store_id FK
        text external_id
        text current_stage "placed | paid | shipped | delivered | canceled"
        timestamptz placed_at
        text tracking_code "nullable"
        timestamptz created_at
        timestamptz updated_at
    }
    orders_orderevent {
        bigint id PK
        uuid organization_id FK
        bigint order_id FK
        text type
        timestamptz occurred_at
        bigint inbound_event_id FK "nullable, ON DELETE SET NULL"
        timestamptz created_at
    }
    sla_slapolicy {
        bigint id PK
        uuid organization_id FK
        uuid store_id FK
        text stage "handling | transit"
        smallint target_business_days "CHECK > 0"
        timestamptz updated_at
    }
    sla_storedayoff {
        bigint id PK
        uuid organization_id FK
        uuid store_id FK
        date day
        text reason
    }
    sla_stageclock {
        bigint id PK
        uuid organization_id FK
        bigint order_id FK
        text stage "handling | transit"
        smallint target_business_days
        timestamptz started_at
        timestamptz due_at
        timestamptz finished_at "nullable"
        text status "on_track | at_risk | breached | met | missed | canceled"
    }
    alerts_alertsetting {
        bigint id PK
        uuid organization_id FK
        uuid store_id FK "unique"
        text_array recipients
        bool notify_at_risk
        bool notify_breached
    }
    alerts_notification {
        bigint id PK
        uuid organization_id FK
        bigint order_id FK
        text stage
        text level "at_risk | breached"
        timestamptz created_at
        timestamptz emailed_at "nullable"
    }
    integrations_connection {
        bigint id PK
        uuid organization_id FK
        uuid store_id FK
        text provider "nuvemshop | melhorenvio"
        text external_account_id
        bytea access_token_encrypted
        bytea refresh_token_encrypted "nullable"
        timestamptz expires_at "nullable"
        text status "active | revoked | error"
    }
```

SLA stage names: `handling` is `paid → shipped`, `transit` is
`shipped → delivered`.

## Constraints and indexes

| Table | Unique | Indexes | Why |
|---|---|---|---|
| `accounts_membership` | `(user_id, organization_id)` | | One membership per user per organization |
| `accounts_invite` | `token_hash` | | Only the hash of the token is stored |
| `stores_apikey` | `key_id` | | Lookup by header without tenant context |
| `ingestion_inboundevent` | `(store_id, source, external_event_id)` | partial `(received_at) WHERE status = 'pending'` | Idempotency; the worker picks pending events cheaply |
| `orders_order` | `(store_id, external_id)` | `(store_id, current_stage)`, `(store_id, tracking_code)` | One order per external id; list filters; tracking match in phase 7 |
| `orders_orderevent` | | `(order_id, occurred_at)` | Timeline ordered by event time |
| `sla_slapolicy` | `(store_id, stage)` | | One target per stage |
| `sla_storedayoff` | `(store_id, day)` | | |
| `sla_stageclock` | `(order_id, stage)` | partial `(due_at) WHERE finished_at IS NULL AND status <> 'canceled'` | One clock per stage; the beat job scans only open clocks |
| `alerts_alertsetting` | `store_id` | | |
| `alerts_notification` | `(order_id, stage, level)` | partial `(organization_id, created_at) WHERE emailed_at IS NULL` | Alert sent once; hourly batch finds unsent ones |
| `integrations_connection` | `(store_id, provider)` | | One connection per provider per store |

Every tenant table also gets an index that starts with `organization_id`
wherever RLS filtering would otherwise scan; in practice the `store_id`
indexes above cover the hot paths, since a store belongs to one organization.

## Row Level Security

**Under RLS (business data):** `stores_store`, `ingestion_inboundevent`,
`orders_order`, `orders_orderevent`, `sla_slapolicy`, `sla_storedayoff`,
`sla_stageclock`, `alerts_alertsetting`, `alerts_notification`,
`integrations_connection`.

Each of them gets the same policy, for all commands:

```sql
alter table orders_order enable row level security;
alter table orders_order force row level security;
create policy tenant_isolation on orders_order
  using (organization_id = nullif(current_setting('app.current_org', true), '')::uuid)
  with check (organization_id = nullif(current_setting('app.current_org', true), '')::uuid);
```

`current_setting(..., true)` returns null when the setting is missing, and `''`
once a `SET LOCAL` has expired on a pooled connection. `nullif(..., '')` turns
both into null, so a query without a tenant context matches no rows instead of
failing open or raising on `''::uuid`.

**Not under RLS (tenant directory, no business data):** `accounts_user`,
`accounts_organization`, `accounts_membership`, `accounts_invite`,
`stores_apikey`. They are needed before a tenant is known (login, choosing an
organization, accepting an invite, resolving an API key). Access to them goes
only through narrow, reviewed code paths and is covered by permission tests.

**Database roles:**

- `arrivo_owner` owns the tables and runs migrations.
- `arrivo_app` is used by Django and Celery at runtime. It has DML rights
  only, no `BYPASSRLS`, and does not own the tables. `force row level
  security` also covers the owner, so a mistake in role setup still does not
  leak.

## Data retention

- `ingestion_inboundevent`: processed and rejected events older than 90 days
  are deleted by a Celery beat job. Orders and their timeline are kept:
  `orders_orderevent.inbound_event_id` becomes null through a composite FK
  `ON DELETE SET NULL (inbound_event_id)` (PostgreSQL 15+ column list), so
  `organization_id` stays set.
- Events still pending 24 hours after receipt are marked rejected (`processing: failed`).
- Rejected events keep `event_type` and `occurred_at` when those fields are
  valid (a choice value and a timestamp, no PII): blank/null only when that
  field is itself invalid.
- Demo organization: deleted and recreated nightly.
- Customer data: none until phase 7. When the customer pre-alert arrives,
  its fields and their retention get their own section here.
