# Paid report recovery and operator runbook

No code deploy, DB schema change, live checkout, or customer resend occurs merely
by merging this branch. The recovery command defaults to read-only. The inline
Horoscope parser behavior changes on deploy, independent of the scheduled sweep.

## Failure paths

| Failure | Automatic response | Human intervention |
|---|---|---|
| Invalid or rejected Horoscope JSON | Retry only that part once; still validate | Repeated validation failures exhaust the bounded sweep |
| AI rate limit/network or temporary PDF generation failure | Existing Failed stage, then up to two recovery dispatches | After exhaustion, fix persistent evidence/config/model problem |
| Payment verified, report never dispatched | Recover Pending from the payment ledger | Unknown product or disabled generator requires review |
| Queued or Processing stops making progress | Wait 15 or 90 minutes respectively; flag it | Check queue/worker or dead task before resuming; no unsafe concurrent reclaim |
| SMTP explicit 4xx or no generated PDF file | Retry delivery; regenerate missing temporary PDF only when there is no known successful send | Stop after two sweep retries |
| Ready but never attempted | Retry after delivery grace period | After retry budget |
| Bad recipient, auth/config error, SMTP explicit 5xx | No automatic resend | Verify address or fix relay, then retry as operator |
| Disconnect after DATA or crash/DB error after relay acceptance | Keep SENDING; flag after grace period; no blind resend | Verify provider activity, then reconcile or retry |
| Payment ledger has an order ID but order is not paid | Flag mismatch; never process | Reconcile matching payment and order |
| Customer bounce/spam or provider captured with no ledger row | Not observable in current application | Requires relay bounce webhook or scheduled Razorpay-side reconciliation |

This is not exactly-once inbox delivery: SMTP acceptance, inbox delivery and
delivery receipt are different. Current private temporary PDF behavior is
preserved. A blank download reference after SENT is deliberate. Lack of an
artifact before any known send triggers regeneration, not retention in a new
store. Do not put report files in public buckets.

## Controlled rollout

1. Test fake checkout/generation/SMTP against a dedicated staging database.
   Ensure customer reports and secrets cannot reach production or be mailed
   externally. Exercise malformed A/B, duplicate calls, SMTP rejection, lost
   ACK, and worker/queue stalls. Only run staging preview after deploying code.
2. Apply the additive PostgreSQL SQL in
   `migrations/manual/report_recovery_state.sql` through the team's normal
   DB change process, before enabling apply mode. No automatic DDL.
3. Start with read-only:
   `python -m modules.payments.auto_report_recovery --since-utc <activation-UTC>`.
   Use an explicit UTC activation date; do not sweep legacy paid orders.
4. Add `--apply` only after reviewing preview. Run as a single scheduler
   every 5 minutes with `USE_CELERY=True`, the production-equivalent worker
   and broker. Recover no more than 50 actual dispatch/delivery attempts per
   run and two per phase per order with 15-minute spacing.
5. Route `paid_report_operator_required` to an approved internal channel
   using the existing monitoring/log drain; no customer data is in this
   event. Set a separate missed-run/failed-run alarm. This proposal does not
   provision a Render cron, configure a notification destination, or send
   alerts to the team until monitored rollout. `report_recovery_state` retains
   reason, time and retry count for operator investigation; check live order
   status before acting on a stored flag.

To disable the sweep, remove `--apply` or stop the scheduled command; do not
reset the retry ledger merely to clear a notification. No historical sends
are replayed by default.
