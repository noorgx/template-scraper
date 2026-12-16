# 0004. Postgres as template store and repair queue

Date: 2026-12-16. Status: accepted.

## Decision
- `templates`: every version kept with its tokens, cost and validation. A partial unique index allows one active template per site; activation retires the old one in the same transaction.
- `drift_events` is the repair queue:
  - one open event per site (partial unique index), so many drifting runs cause one repair
  - workers claim with `FOR UPDATE SKIP LOCKED` and a 15-minute lease
  - a crashed repair is retried after the lease expires
  - after 3 failed attempts the event becomes `failed`
- No broker: repair volume is a few events per site per year.
