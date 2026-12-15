# Paid report tracking: durable capture (no outbound traffic in this change)

Razorpay can confirm payment while checkout never returns. The existing GTM event depends
on the browser receiving confirmation, so do not use a browser callback as the durable
purchase source. This job polls committed Razorpay claims and records a local, minimal
purchase outbox idempotently. It never modifies checkout, payment, reporting, delivery, or ads.
A database migration adds only the outbox and an installation-time history floor.

## Staging verification and operation

1. Apply the migration to a disposable database; set a staging-only explicit go-live
   UTC time. No historical event (#408/#413 included) is eligible, even if an earlier
   command watermark is entered.
2. Configure a dedicated SQLAlchemy `PURCHASE_CAPTURE_DATABASE_URL` via secret storage (prefer a role limited to input-table SELECT and outbox INSERT). Run `python -m modules.payments.purchase_tracking_capture --go-live YYYY-MM-DDThh:mm:ssZ`
   for a dry-run count. Adding `--apply` writes local rows only (never a provider event).
   No recurring worker is scheduled by this PR. After staging verification, schedule
   the capture command with the same go-live watermark at a cadence agreed by the operator.
3. Make one sandbox payment and close the browser before its success step. Verify the
   paid order and claim first, then check for one outbox row after running twice.
   Simulate no consent and verify the nullable/false decision stays unchanged.
4. Do not truncate this table or roll back its migration while a future sender is active.
   Forward database/worker failures to existing job-failure alerting when scheduling.

## Intentional release blockers for provider delivery (not implemented here)

* **GA4:** Persist the real GA client ID and checkout session ID only under allowed
  analytics consent. No fake client/session IDs. Verify Measurement Protocol property
  and credentials in staging; validate with the debug endpoint, then one real staging
  event. Retain consent updates and never resend from this queue outside the provider
  window. Browser/server dedup needs the same transaction ID; prefer explicit single
  ownership for the GA4 purchase tag after reconciliation. Do not suppress other
  browser purchases merely by turning on a global GTM flag.
* **Meta:** Verify production dataset, pixel/tag destination and ownership independently.
  Store properly captured matching identifiers on eligible, consented orders
  (e.g. real `_fbc` and `_fbp`), not fabricated timestamps or synthetic IDs.
  Use provider credential storage and matching `Purchase` / `event_id` in the
  browser and server before any dual send. Null or denied consent is not a grant.
  Do not log identifiers, payloads, or token-bearing URLs.
* Sender needs per-destination durable receipt/attempt state, retries with bounded
  backoff and deadlines, safe handling for acknowledgement-lost deliveries, redacted
  operator alerts, and no historical replay. Verify production eligibility and consent
  semantics before enabling a staged provider, never as a side effect of migration.
* Acceptance: a payment with the tab closed yields one purchase per eligible configured
  destination; a normal browser plus server event still counts once. Check two real
  sandbox flows and an opt-out flow; never replay #408 or #413.

## Meta Conversions API (modules/payments/meta_capi.py)

Server `Purchase` per paid Razorpay report order, `event_id = ord_<order id>` (the browser's
`transaction_id`). The GTM Meta Purchase tag must use the same value as its Event ID so Meta
deduplicates browser + server into one purchase.

* Sent right after the FINALIZED payment commit (background thread), plus
  `python -m modules.payments.meta_capi --retry` for failed/missed sends (max 5 attempts, 7 days).
* Off unless `META_CAPI_ENABLED=true`, `META_PIXEL_ID`, `META_CAPI_ACCESS_TOKEN` and
  `META_CAPI_GO_LIVE_UTC` (ISO time with offset; nothing paid before it is ever sent) are set.
  Optional: `META_CAPI_TEST_EVENT_CODE` (Events Manager "Test events"), `META_GRAPH_API_VERSION`.
* Match keys: hashed email/phone/country; `_fbc`/`_fbp`, client IP and user agent are captured at
  checkout and stored on `order_attributions` only when advertising identifiers are allowed (same
  rule as the browser: explicit choice wins; no choice is allowed only under NORMAL/US_PRIVACY).
  Orders without that consent are recorded as `skipped` in `meta_capi_deliveries`, never sent.
