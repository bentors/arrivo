# Arrivo: architecture and design

Arrivo (Italian for "arrival") tracks orders for small online stores and tells
the merchant, before it happens, when an order is about to miss its delivery
promise.

Status: approved design, before implementation. Date: 2026-11-26.

## 1. Intent

Small Brazilian stores promise "ships in 2 business days" and find out they
broke the promise when the customer complains. Arrivo gives each order a
timeline, measures every stage against a service level (SLA) the store
defines, and warns the merchant while there is still time to act.

Arrivo is a portfolio project that must look and behave like a real product.
It is the author's public proof of full-stack work with Django and
TypeScript. It has to work end to end, have a public demo and, ideally, a few
real stores using it for free. It must stay open to becoming a paid product
later without a rewrite.

## 2. Goals, non-goals, anti-goals

**Goals**

- Multi-tenant from day one: many organizations, each with its own stores,
  users and API keys, strictly isolated.
- Ingest order events from three kinds of sources through one pipeline: a
  generic signed API (stores with their own site), Nuvemshop (e-commerce
  platform) and Melhor Envio (shipping and tracking).
- Per-store SLA per stage, in business days, aware of Brazilian holidays.
- Alerts by email when an order is at risk or has breached its SLA.
- A dashboard: late orders, SLA met per period, average time per stage.
- Runs at zero cost, including a public demo.
- Code a reviewer would be glad to read: tests, CI, typed API contract,
  documented decisions.

**Non-goals (for now)**

- Billing, plans, terms of service and support processes. The data model
  must not block them later; nothing is built for them now.
- Checkout, inventory, label purchase, customer-facing tracking app.
- Platforms other than Nuvemshop; carriers other than Melhor Envio.
- Native mobile apps.

**Anti-goals (failure even if it works)**

- One organization can ever see another organization's data. (Inside an
  organization every member sees every store; per-store permissions are a
  later product feature.)
- A webhook accepted without a valid signature, or processed twice.
- Infrastructure work crowding out the product (no Kubernetes, no AWS bill).
- Copying code, domain concepts or features from the author's employer.
  Arrivo has no "audit trail" or "report generation" feature; the stored
  event history is simply the order timeline.

## 3. Constraints

- **Zero cost.** Every service on a free tier with no expiry.
- **Solo developer**, part time.
- **Public repository** on GitHub (`bentors/arrivo`), MIT license.
- **Docker everywhere.** Every command runs inside containers in development.
- **Language:** code, docs, commits and API in English. The dashboard UI and
  emails in Brazilian Portuguese (pt-BR), since the users are Brazilian
  stores.
- **Privacy (LGPD).** Store only the customer data a feature needs. Until the
  customer pre-alert (phase 7), Arrivo stores no customer personal data.

## 4. Approaches considered

| Approach | Trade-off | Decision |
|---|---|---|
| **1. Modular Django monolith + React SPA, shared-schema tenancy with Postgres Row Level Security, single VM with Docker Compose** | Cheap and simple; isolation enforced twice (app + database); you run the server yourself | **Chosen** |
| 2. Same app on AWS (ECS Fargate, RDS, ElastiCache, Terraform) | Strong for cloud roles, but about US$60-100/month and weeks of infrastructure work | Rejected now; containers keep the door open |
| 3. Schema per tenant (django-tenants) on a PaaS (Render/Railway) | Stronger isolation out of the box, but N-times migrations, harder cross-store metrics; free PaaS tiers sleep and drop webhooks | Rejected |

Hosting moved from a paid VPS to Oracle Cloud Always Free after the zero-cost
constraint was set.

## 5. Architecture overview

```
 Store site / Nuvemshop / Melhor Envio
              │  HTTPS (signed webhooks)
              ▼
 ┌──────────────── Oracle VM (Docker Compose) ────────────────┐
 │  Caddy ── /      → React SPA (static build)                 │
 │        └─ /api/* → Django + DRF (gunicorn)                  │
 │                       │ writes raw InboundEvent, returns 202│
 │                       ▼                                     │
 │                Redis ◄──► Celery worker + Celery beat       │
 │                       │ normalize → Order timeline → SLA    │
 │                       ▼                                     │
 │                  PostgreSQL (RLS)                           │
 └─────────────────────────────────────────────────────────────┘
       Email: Resend or Brevo (SMTP)    Errors: Sentry
       Backups: pg_dump → OCI Object Storage
```

The SPA and the API share one origin, so the dashboard uses Django session
cookies with CSRF protection. No JWT.

## 6. Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.13, Django 5.2 LTS, Django REST Framework, drf-spectacular (OpenAPI) |
| Jobs | Celery + Celery beat, Redis as broker |
| Database | PostgreSQL 17 with Row Level Security |
| Frontend | React + TypeScript, Vite, React Router, TanStack Query, types generated from the OpenAPI schema with `openapi-typescript` |
| Charts | Recharts |
| Styling | Left to the builder (Tailwind is the expected default) |
| Tests | pytest + pytest-django (backend), Vitest + Testing Library (frontend) |
| Quality | ruff (lint + format), mypy with django-stubs, ESLint, `tsc --noEmit` |
| Email | Django SMTP backend pointed at Resend or Brevo free tier |
| Errors | Sentry free tier |
| CI | GitHub Actions |

## 7. Repository layout

```
arrivo/
├── backend/          Django project (config/) and apps
├── frontend/         Vite + React + TS dashboard
├── compose.prod.yaml production stack (images from GHCR)
├── docs/
│   ├── architecture.md   this document
│   └── adr/              one file per significant decision
├── compose.yaml      development stack
├── Makefile          short aliases for docker compose commands
└── README.md
```

## 8. Domain model

Django apps and their main models. Every tenant-owned table carries
`organization_id`. Tables, types, keys, indexes and RLS policies are detailed
in [database.md](database.md).

- **accounts**: `User` (email login), `Organization`, `Membership`
  (user, organization, role: `owner`, `member` or `viewer`), `Invite`
  (token hash, organization or none, role, expires at, used at).
- **stores**: `Store` (organization, name, timezone default
  `America/Sao_Paulo`), `ApiKey` (store, key id, encrypted secret, created,
  revoked).
- **ingestion**: `InboundEvent` (store, source, external event id,
  sanitized payload, received at, status: `pending`/`processed`/`rejected`,
  error). Unique on `(store, source, external_event_id)`.
- **orders**: `Order` (store, external id, current stage, placed at,
  tracking code),
  `OrderEvent` (order, type, occurred at, source event). The timeline is the
  ordered list of `OrderEvent`.
- **sla**: `SlaPolicy` (store, stage, target in business days),
  `StoreDayOff` (store, date, reason), `StageClock` (order, stage, target
  days copied from the policy, started at, due at, finished at, status).
- **alerts**: `AlertSetting` (store, recipients, enabled levels),
  `Notification` (order, stage, level, created at, emailed at). Unique on
  `(order, stage, level)` so an alert is sent once.
- **integrations** (phases 6-7): `Connection` (store, provider, encrypted
  OAuth tokens, status).

### Order stages

`placed → paid → shipped → delivered`, plus the terminal `canceled`.
SLA stages are the transitions the store can control or measure:
`paid → shipped` (handling time) and `shipped → delivered` (transit time).

Events can arrive out of order or late. The timeline is ordered by
`occurred_at`, never by arrival. An event for an earlier stage arriving after
a later one is recorded in the timeline but does not move the order back.

Rules for messy event streams (the clocks are always derived from the
timeline, so these rules are applied by recomputing, not by patching):

- **Duplicate stage events** (two `order.shipped` with different times): the
  earliest `occurred_at` is the one that counts.
- **Skipped stage** (`shipped` with no `paid`): the missing stage is not
  invented. A clock whose start event is missing is not created and does not
  enter the metrics; the next clock starts normally.
- **Late earlier event** (`paid` arrives after `shipped`): the clock it starts
  is created and closed immediately with the real times, so the metric is
  correct.
- **Canceled** while a clock is open: the clock becomes `canceled` and is
  excluded from SLA metrics.
- **Late event proving the stage ended on time** after a breach alert: the
  clock is corrected to `met`. The alert already sent stays in history; no
  retraction email.

## 9. Multi-tenancy and isolation

Two independent layers. Either one alone would prevent a leak; both are
required.

1. **Application layer.** Tenant-owned models use a default manager that
   requires an active organization context. Views resolve the organization
   from the session (dashboard) or from the API key (ingestion). Querying a
   tenant model without a context raises an error instead of returning
   everything.
2. **Database layer (RLS).** Every tenant table has a policy
   `organization_id = nullif(current_setting('app.current_org', true), '')::uuid`.
   The org-scoped base view runs `SET LOCAL app.current_org = '<id>'` inside
   the request transaction (`ATOMIC_REQUESTS = True`; middleware runs outside
   it). Celery tasks do the same per task, per organization. The application
   connects as a role that does not own the tables and lacks `BYPASSRLS`;
   migrations run as a separate owner role.

Isolation is proven by tests: a test that deliberately bypasses the
application filter and confirms the database still returns nothing from
another organization.

Paths that legitimately need no tenant (signup, login, API key lookup by key
id, provider webhooks before the store is known) use explicit, narrow,
reviewed code paths. The API key lookup table is readable without a tenant
context by design; it holds no business data.

## 10. Ingestion

One pipeline for every source:

```
receive → verify → validate/sanitize → store InboundEvent → 202 | 400 → (Celery) normalize → apply to Order → recompute StageClocks
```

The HTTP handler does as little as possible: authenticate, check the
signature, validate and sanitize the body, save the event and return. Everything else runs in Celery, so
a slow database or a bug in normalization never makes a sender retry storm.

### Generic signed API

`POST /api/v1/events`

Headers:

- `X-Arrivo-Key-Id`: public id of the store's API key.
- `X-Arrivo-Timestamp`: Unix seconds.
- `X-Arrivo-Signature`: `sha256=` + hex HMAC-SHA256 of
  `"{timestamp}.{raw body}"` with the key secret.

Rules:

- Reject if the timestamp is more than 5 minutes from server time.
- Compare signatures in constant time.
- Duplicate `event_id` for the same store: return `200` with the original
  receipt (whatever its status), do not process again.
- Validation happens at receive time, not in Celery: the raw body is not
  stored, so the serializer that sanitizes it is also the validator. A new
  valid event is stored `pending` and answered `202`. A new invalid event
  with a usable `event_id` is stored `rejected` with its error codes (never
  the input values) and answered `400`. A missing or unusable `event_id` or
  a non-JSON body is answered `400` and nothing is stored. Auth failures
  are `401` and nothing is stored. Celery only processes valid events.
  Receipt body: `{"id", "status", "error"}`. The sender-facing contract is
  in `docs/ingestion.md`.
- Only known, allowlisted fields are stored. The raw body is never
  persisted, so customer names, emails or addresses a sender includes by
  mistake never reach the database or the logs. Provider adapters apply the
  same rule at receive time.
- Secrets are shown once at creation, stored encrypted (Fernet, key from the
  environment), never logged. A store can hold two active keys to rotate
  without downtime.
- Rate limited per key.

Body:

```json
{
  "event_id": "evt_01J...",
  "type": "order.paid",
  "occurred_at": "2026-12-03T14:05:00-03:00",
  "order": {
    "external_id": "SS-1042",
    "placed_at": "2026-12-03T13:58:00-03:00",
    "tracking_code": null
  }
}
```

Types: `order.created`, `order.paid`, `order.shipped`, `order.delivered`,
`order.canceled`. The schema is published in the OpenAPI document. Unknown
fields are ignored; invalid events are stored as `rejected` with the reason,
visible to the store.

### Provider adapters (phases 6-7)

Nuvemshop and Melhor Envio webhooks enter through their own endpoints, are
verified with the provider's mechanism, stored as `InboundEvent` with their
`source`, and mapped by an adapter to the same internal event types. Nothing
after normalization knows where an event came from.

## 11. SLA engine

- A store defines a target per SLA stage in business days (for example
  `paid → shipped: 2`, `shipped → delivered: 7`). New stores get sensible
  defaults.
- Business days exclude weekends, Brazilian national holidays (the `holidays`
  Python package) and the store's own `StoreDayOff` dates. Regional holidays
  are left out for now. Days are counted in the store's timezone.
- **Counting rule:** the day the stage starts never counts. The deadline is
  23:59:59 of the Nth business day after the start day. Paid Monday 23:00
  with target 2 → due Wednesday 23:59:59. Paid Saturday with target 2 → due
  Tuesday 23:59:59.
- When a stage starts, Arrivo creates a `StageClock`, copies the policy
  target onto it and computes `due_at`. Changing a policy applies only to
  clocks created afterwards (when the stage's start event is processed). If a late event corrects `started_at`,
  `due_at` is recomputed with the target stored on the clock. Changing the
  store timezone recomputes the open deadlines.
- **Clocks are derived from the timeline.** After every processed event the
  order's clocks are recomputed from its events, so a late or out of order
  event corrects them. Handling runs from `order.paid` to `order.shipped`;
  transit runs from `order.shipped` to `order.delivered`.
- **Default targets are lazy.** The defaults are 2 business days for handling
  and 7 for transit. A store has policy rows only after it saves its policy;
  any stage without a row falls back to the default, so existing stores need
  no data migration. Targets are 1 to 60 business days (API validation).
- **When `due_at` changes.** It is recomputed while the clock is open, or when
  `started_at` changes, always using the target stored on the clock. A
  finished clock keeps its `due_at`. Changing the policy changes no existing
  clock. Adding or removing a day off recomputes `due_at` and status of
  the store's open clocks, never finished ones.
- **Earliest event per type counts.** The start is the earliest start event
  and the finish is the earliest finish event. A finish earlier than its start
  is clamped to the start, so the clock has zero duration and is `met`, and
  metrics never see negative durations.
- **Cancellation.** If the timeline has an `order.canceled` event, every clock
  without a finish becomes `canceled`. A clock that already has a finish keeps
  `met` or `missed`.
- **No start event, no clock.** A stage with no start event has no clock; if
  one exists anyway it is deleted, so clocks always match the timeline.
- **Breached is not final.** A late finish event turns a `breached` clock into
  `met` or `missed` on the next recompute.
- Status of a clock: `on_track`, `at_risk` (80% or more of the wall-clock
  time between `started_at` and `due_at` used), `breached` (past `due_at`, not finished), `met`, `missed` (finished
  after `due_at`).
- Celery beat runs every 15 minutes and only updates the statuses of open
  clocks (`on_track` to `at_risk` to `breached`), using the same Python rule as
  the recompute, so there is one rule in one place. It scans all open clocks
  per organization; the rules move into SQL on `due_at` if open clocks pass
  about 100k. After the statuses are updated, the same job generates alert
  notifications (section 12).

## 12. Alerts

- **Settings.** Each store has an `AlertSetting` with up to 10 recipients and
  two switches, `notify_at_risk` and `notify_breached`, both on by default.
  A store with no setting or no recipients gets no alerts. Settings are
  edited on the "Alertas" page (`GET`/`PUT
  /api/orgs/<org>/stores/<store>/alert-settings/`).
- **Generation.** Inside the 15-minute `refresh_open_clocks` job, after the
  statuses are updated, one `INSERT ... SELECT ... ON CONFLICT DO NOTHING` per
  organization records a `Notification` for every open clock that is
  `at_risk` or `breached`, only for stores that have recipients and have that
  level enabled. The unique `(order, stage, level)` makes it once per order,
  stage and level. No `at_risk` notification is created when a `breached` one
  already exists for the same order and stage, emailed or not. The insert takes only key-share locks on orders, which don't
  conflict with ingestion's no-key update lock, so it never blocks ingestion.
  Generation runs in its own savepoint; if it fails for an organization, the
  error is logged, that organization's status refresh is kept and the job
  moves on to the next organization.
- **Emails are batched.** A separate beat job runs at minute 5 of every hour, after the
  refresh at minute 0 has committed.
  For each store with unsent notifications it opens one tenant transaction,
  sends one email to the recipients and marks the notifications as emailed.
  This keeps a busy store inside the free email quota (Resend about 100/day,
  Brevo about 300/day). The interval is fixed by the beat schedule.
- **Stale notifications are deleted, not sent.** Before sending, unsent
  notifications whose clock is gone or `canceled`, whose level is now
  disabled, or whose store has no setting or no recipients are deleted. A
  clock that finished as `met` makes its notifications stale (the order
  recovered). A clock finished as `missed` still counts, so its notification is
  sent; the email shows the due date. A notification
  is also deleted when its clock is still open and its status no longer
  matches the notification's level (for example a day off moved `due_at` and
  the clock went back to `at_risk` or `on_track`). An `at_risk` notification is
  deleted too when the same order and stage has a surviving `breached` one, so
  the email shows only "atrasado".
- **Email shape.** Plain, short pt-BR email with a link to each order in the
  dashboard. At most 20 lines, breached first and then earliest `due_at`; any
  remaining orders (distinct orders not already listed) are one last line,
  "+N outros pedidos — ver lista", linking to the orders list.
- **Failures.** A store whose send fails is logged and skipped; the other
  stores continue and its notifications stay unsent for the next hour. The
  email is sent before the commit, so a failed commit after a sent email
  re-sends it the next hour. An outbox table would fix that if it ever
  matters.
- Customer pre-alerts (pickup and delivery notice to the end customer) are
  phase 7, opt-in per store, and are the first feature that stores customer
  email addresses.

## 13. Dashboard

- **Signup is invite-only.** A superuser creates a single-use invite link
  that expires in 7 days. Accepting it creates the user and a new
  organization with that user as `owner`. Owners can invite members to their
  organization the same way. Open self-service signup (with email
  verification and abuse limits) waits for the product stage.
- Login, password reset by email, organization and store switcher, store settings (SLA
  policy, days off, alert recipients), API keys (create, show once, revoke).
- Orders list with filters (stage, SLA status, period) and an order page with
  the timeline and stage clocks.
- Overview: late and at-risk orders now, SLA met per week, average time per
  stage, rejected events.
- Responsive, accessible basics (labels, contrast, keyboard navigation).

### Dashboard endpoints

All are `GET`, open to any member (viewers included), scoped to the store
(a store or order outside the organization, or an order of another store, is
a 404).

- **Orders list**: filters by stage, SLA status and period; newest first
  (`-placed_at`, `-id`); paginated, 25 per page, as
  `{count, next, previous, results}`. Pagination is set per view, never
  globally, so the store list stays unpaginated. The rejected events list is
  paginated the same way.
- **Order detail**: the order, its event timeline and its stage clocks.
- **Overview**: counts of late and at-risk orders, a weekly series, average
  time per stage and the rejected-event count.

**SLA status of an order** is the status of its open clock (not finished and
not `canceled`) if it has one, otherwise the status of its latest clock; an
order with no clock has none (shown as "—", not a filter option).

**Overview definitions**
- Late / at risk: distinct orders of the store with an open clock in
  `breached` / `at_risk`.
- Weekly: the last 12 weeks including the current one, weeks starting Monday
  in the store timezone; `met` and `missed` count the clocks finished that
  week (`canceled` excluded). The chart shows `met / (met + missed)`, and a
  week with no finished clocks has no bar.
- Stage average: mean of `finished_at - started_at` of `met` and `missed`
  clocks finished in the last 30 days, per stage; none means no value.
- Rejected: rejected inbound events received in the last 7 days.

## 14. Deployment

All free tier, no expiry:

| Need | Service |
|---|---|
| Server | Oracle Cloud Always Free, Ampere A1 ARM VM, Ubuntu |
| HTTPS + reverse proxy | Caddy with automatic Let's Encrypt |
| Domain | DuckDNS subdomain, `arrivo.duckdns.org` |
| Images | Built for `linux/arm64` in GitHub Actions, pushed to GHCR |
| Deploy | GitHub Actions over SSH: pull images, run migrations, restart |
| Backups | Daily `pg_dump`, kept 14 days in OCI Object Storage |
| Email | Resend or Brevo free tier via SMTP |
| Errors | Sentry free tier (backend and frontend) |

Risks and answers:

- Oracle requires a credit card for identity check (no charge).
- ARM capacity in the São Paulo region is sometimes exhausted; retry or use
  another region.
- Oracle may reclaim idle Always Free instances. Check the current rule when
  deploying; Celery beat keeps the VM active.
- **Fallback:** the whole stack runs locally with `docker compose up`, and
  the README shows a recorded demo.

### Public demo

A `seed_demo` management command creates a demo organization with fictional
stores and a few hundred orders spread across stages and SLA states. It lives
in the production database as an ordinary tenant, so RLS isolates it like any
other. The public login is `visitante@arrivo.invalid` / `arrivo-demo`, a
`viewer` enforced by the API (every write is refused server side). The demo
also has an owner account whose password is not public. With
`ARRIVO_DEMO_RESET=1`, the Celery task `accounts.tasks.reset_demo` runs at
04:00 and recreates only the demo organization, giving the owner a random
password that is never logged. Password reset emails are skipped for the demo
addresses. In production the demo is seeded only through the `reset_demo` task;
never run `seed_demo` there with a known password (without `--password` it
uses a random one outside DEBUG).

### Production stack

`compose.prod.yaml` runs Postgres, Redis and the backend image three times
(`api` under gunicorn, Celery `worker` and `beat`), plus the web image:
Caddy serving the built SPA and proxying `/api` to the backend. Only Caddy
publishes ports (80 and 443); everything else stays on the internal network.
The backend runs as a non-root user (uid 1000). CI builds both images for
arm64 and pushes `ghcr.io/bentors/arrivo-backend` and
`ghcr.io/bentors/arrivo-web` to GHCR on every push to `main` (`images` job in
`ci.yml`). The step-by-step runbook, `docs/deploy.md`, comes in phase 5b.

All configuration comes from the environment; `.env.prod.example` lists every
variable. Settings refuse to start on three bad setups rather than run weakly (the other
variables are not validated at startup):

- `DJANGO_SECRET_KEY` must be set outside DEBUG.
- The Fernet key must be valid.
- `DJANGO_NUM_PROXIES` must be at least 1 outside DEBUG. Behind Caddy, `1` makes the client IP the one Caddy saw,
  so per-IP limits are not spoofable through `X-Forwarded-For`.
- Throttle counters live in Redis (cache database 1) so all gunicorn workers
  share them. The database connection has a connect timeout.
- HSTS and the proxy SSL header are on, and `CSRF_TRUSTED_ORIGINS` is set
  from the environment.
- Email goes through SMTP settings from the environment (Brevo).
- Sentry starts only when a DSN is set. It never receives user info,
  cookies, HTTP request bodies or local variables.

Failed signature authentication on `POST /api/v1/events` is limited to 20 per
minute per client IP; past that the IP gets `429` until the window passes.
A sender whose clock is skewed beyond the 5-minute tolerance can therefore
lock its own IP out for about a minute.

## 15. Testing and CI

- Backend: unit tests for signature checks, business-day math, stage clock
  transitions and event ordering; API tests for ingestion and permissions;
  isolation tests against a real PostgreSQL with RLS on.
- Frontend: component tests for the main screens and the API key flow.
- CI on every push and pull request: ruff, mypy, pytest, ESLint, `tsc`,
  Vitest, a check that generated API types are up to date, and an image
  build.

## 16. Phases

Each phase ends with something that works and is merged.

0. **Foundation.** Repository, development Compose, Django + DRF skeleton,
   Vite + React + TS skeleton, OpenAPI-to-TypeScript pipeline, CI.
1. **Accounts and stores.** Invite-only signup (see section 13), login, organizations, memberships,
   stores, API keys, RLS and isolation tests, dashboard shell.
2. **Generic ingestion.** Signed, idempotent event API, raw event storage,
   Celery normalization, order timeline, rejected events visible.
3. **SLA engine.** Policies, business-day calendar, stage clocks, beat job.
4. **Alerts and dashboard.** Email alerts, orders list, order page, overview
   metrics.
5. **Deployment.** Oracle VM, production Compose, Caddy, DuckDNS, GHCR,
   deploy workflow, backups, Sentry, public demo.
6. **Nuvemshop.** Partner app, OAuth connection, webhook adapter.
7. **Melhor Envio.** OAuth connection, tracking webhooks, customer pre-alerts.

Deployment comes before the integrations because provider webhooks need a
public URL.

## 17. Open to becoming a product

Nothing is built for this now, but nothing blocks it:

- Billing attaches to `Organization`.
- Open signup replaces the superuser invite step; the rest of the flow stays.
- Usage limits can be enforced at ingestion per organization.
- Containers move to a managed cloud without code changes.

## 18. Left to the builder

- Styling approach and component library.
- Exact rate limit values, pagination style, error response format.
- Default SLA targets for new stores.
- Choice between Resend and Brevo.
- Folder structure inside each Django app and the frontend.
