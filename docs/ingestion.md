# Sending events to Arrivo

`POST /api/v1/events` receives order events from your system. Each request is
signed with an API key secret (created in the store settings, shown once).

## Headers

| Header | Value |
| --- | --- |
| `X-Arrivo-Key-Id` | Public id of the API key (`ak_...`). |
| `X-Arrivo-Timestamp` | Unix time in seconds. Rejected if more than 5 minutes from server time. |
| `X-Arrivo-Signature` | `sha256=` + hex HMAC-SHA256 of `"{timestamp}.{raw body}"` with the key secret. |
| `Content-Type` | `application/json` |

Sign the exact bytes you send. Re-serializing the JSON after signing breaks
the signature.

## Body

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

- `event_id` (string, up to 100 chars): unique per store. Your idempotency key.
- `type`: `order.created`, `order.paid`, `order.shipped`, `order.delivered` or
  `order.canceled`.
- `occurred_at`: when it happened, ISO 8601 with offset (a timestamp without
  an offset is rejected as `naive_datetime`).
- `order.external_id` (up to 100 chars): your order id.
- `order.placed_at`: when the order was placed. Required on every event.
- `order.tracking_code` (up to 64 chars, optional): a non-null value replaces
  the stored one only if its event's `occurred_at` is not older than the
  order's other events; `null` never clears it.

Unknown fields are dropped and never stored. Do not send customer data. The
raw body is never persisted or logged.

## Responses

| Status | Meaning |
| --- | --- |
| `202` | New valid event accepted, processed asynchronously. |
| `200` | Duplicate `event_id`: the original receipt is returned, nothing is processed again. |
| `400` | Invalid event: stored as `rejected` and the receipt carries the reason. |
| `400` | `event_id` missing or unusable, or the body is not a JSON object: `{"event_id": ["invalid"]}`. This is not a receipt and nothing is stored. |
| `401` | Missing or bad headers, bad signature, revoked key or stale timestamp. Nothing stored. |
| `429` | Rate limit (600 requests per minute per key). |

Receipt: `{"id": 1, "status": "pending" | "processed" | "rejected", "error": null | "order.placed_at: required"}`.
`error` lists field paths and error codes, never your values.

## Retries

Retry on `5xx` and `429` with the same `event_id`; duplicates are safe. Never
retry on `400` or `401`: fix the request instead. A rejected `event_id` is
final: send the corrected event with a new `event_id`, except events rejected
with `processing: failed` (Arrivo could not process them within 24 hours);
resend those with the same `event_id`.

## Signing examples

Python. For `secret="sk_test"`, `timestamp="1700000000"` and body
`{"a":1}` this produces
`sha256=fef2f598ea3748ff324c791e52ae0fac70340f964cd15105231f9f71149f999b`,
the same value as the `test_sign_known_vector` test.

```python
import hashlib
import hmac
import json
import time

import requests

secret = "sk_..."
key_id = "ak_..."
body = json.dumps(
    {
        "event_id": "evt_1",
        "type": "order.paid",
        "occurred_at": "2026-12-03T14:05:00-03:00",
        "order": {"external_id": "SS-1042", "placed_at": "2026-12-03T13:58:00-03:00"},
    }
).encode()
timestamp = str(int(time.time()))
signature = "sha256=" + hmac.new(
    secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256
).hexdigest()

requests.post(
    "https://YOUR_HOST/api/v1/events",
    data=body,  # the exact bytes that were signed
    headers={
        "Content-Type": "application/json",
        "X-Arrivo-Key-Id": key_id,
        "X-Arrivo-Timestamp": timestamp,
        "X-Arrivo-Signature": signature,
    },
)
```

TypeScript (Node 18+):

```ts
import { createHmac } from "node:crypto";

const secret = "sk_...";
const keyId = "ak_...";
const body = JSON.stringify({
  event_id: "evt_1",
  type: "order.paid",
  occurred_at: "2026-12-03T14:05:00-03:00",
  order: { external_id: "SS-1042", placed_at: "2026-12-03T13:58:00-03:00" },
});
const timestamp = String(Math.floor(Date.now() / 1000));
const signature =
  "sha256=" + createHmac("sha256", secret).update(`${timestamp}.${body}`).digest("hex");

await fetch("https://YOUR_HOST/api/v1/events", {
  method: "POST",
  headers: {
    "Content-Type": "application/json",
    "X-Arrivo-Key-Id": keyId,
    "X-Arrivo-Timestamp": timestamp,
    "X-Arrivo-Signature": signature,
  },
  body, // the exact string that was signed
});
```
