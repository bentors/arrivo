# 5. Invite-only signup until Arrivo becomes a product

Date: 2026-11-26. Status: accepted.

## Context

The goal for now is a working product with a public demo and a few real
stores, at zero cost. Open signup on a public free VM would need email
verification, abuse limits and support.

## Decision

Signup works only through single-use invite links that expire in 7 days.
A superuser invites a new organization owner; owners invite their own
members. A public demo organization with a read-only `viewer` user shows the
product to anyone.

## Consequences

- Smaller phase 1 and no abuse surface.
- Every new store goes through the maintainer.
- Open signup later replaces only the superuser invite step.
