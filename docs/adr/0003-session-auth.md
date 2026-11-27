# 3. Session cookies for the dashboard, HMAC keys for ingestion

Date: 2026-11-26. Status: accepted.

## Context

Two kinds of clients: people using the dashboard, and systems sending order
events.

## Decision

- The dashboard is served from the same origin as the API and uses Django
  session cookies (`HttpOnly`, `Secure`, `SameSite=Lax`) with CSRF
  protection. No JWT.
- Event senders authenticate with per-store API keys: a public key id plus a
  secret used to sign each request with HMAC-SHA256 over the timestamp and
  raw body. Requests older than 5 minutes are rejected.

## Consequences

- No token storage in the browser and no refresh-token logic.
- Request signing protects against tampering and replay, not just leaked
  bearer tokens.
- Secrets must be stored recoverably (encrypted, not hashed) to verify
  signatures.
