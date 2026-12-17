# Scheduling, recovery, and retry ownership

## Schedule contract

Each schedule specifies:

- `service_id`, `operation` (`service_id` is a configured service instance ID,
  such as `research-radar-theory`)
- `cron` (5-field cron expression) and IANA `timezone`
- `enabled`
- `misfire_policy`: `coalesce` or `skip`
- `overlap_policy`: `skip` or `queue`
- `max_concurrent_runs` (1–10)
- `timeout_seconds`, `max_attempts`
- `notify_on`: list of `new_results`, `partial_results`, `no_new_results`, `final_failure`

Defaults in the schema: `coalesce`, `skip`, `max_concurrent_runs=1`,
`timeout_seconds=1800`, `max_attempts=3`, notifications for `new_results`,
`partial_results`, and `final_failure`.

```yaml
# Two schedules for two instances of the same agent type.
- service_id: research-radar-theory
  operation: collect_and_report
  cron: "0 8 * * 1"
  timezone: Europe/Paris
  enabled: true
  misfire_policy: coalesce
  max_concurrent_runs: 1
  overlap_policy: skip
  timeout_seconds: 1800
  max_attempts: 3
  notify_on:
    - new_results
    - partial_results
    - final_failure

- service_id: research-radar-general
  operation: collect_and_report
  cron: "0 8 * * *"
  timezone: Europe/Paris
  enabled: true
  misfire_policy: coalesce
  max_concurrent_runs: 1
  overlap_policy: skip
  timeout_seconds: 1800
  max_attempts: 3
  notify_on:
    - new_results
    - partial_results
    - final_failure
```

Schedules belong to service instances. The shared agent type (`research-radar`)
can have many schedule rows, one or more per instance, with independent state.

## Semantics

### Misfire policy (scheduler was down / occurrence was missed)

- `coalesce`: all missed occurrences for an enabled schedule produce **one**
  catch-up occurrence. Missed rows are recorded with status `coalesced` and link
  to the catch-up occurrence; one logical run is dispatched.
- `skip`: missed occurrences are recorded as skipped/not dispatched and no
  catch-up run is created. The next future occurrence runs normally.

### Overlap policy

- `skip`: if dispatching would exceed `max_concurrent_runs` (or an active run of
  the same schedule/instance exists), record the occurrence as
  `skipped_overlap` with a reason and do not start work.
- `queue`: keep the occurrence `pending_dispatch` until capacity is available,
  then dispatch it. Duplicate occurrences are still impossible.

### Daylight-saving transitions

Cron is evaluated in the schedule's IANA timezone and stored as a UTC instant.

- **Spring forward** (local time does not exist, e.g. 02:30): fire once at the
  first valid instant after the gap (03:00 local).
- **Fall back** (local time occurs twice, e.g. 02:30): fire once at the first
  occurrence (earlier offset); do not fire a second time at the repeated local
  time.
- `UNIQUE (schedule_id, scheduled_for)` on `schedule_occurrences` prevents
  duplicate occurrences for the same instant, including after restart.

### Collection progress

Collection progress derives from each source's durable checkpoint in the agent,
scoped by `instance_id`, not merely from the last scheduled time. A failed or
partially processed source does not advance its checkpoint, so the next run
re-covers the gap. The report `coverage` block exposes checked/failed sources,
examined count, and checkpoint summaries.

## Durable scheduling flow (planned implementation)

```
scheduler tick
  |  compute due local occurrences -> UTC instants
  |  BEGIN
  |    INSERT occurrence (schedule_id, scheduled_for) ... ON CONFLICT DO NOTHING
  |    if new and not skipped:
  |      INSERT run (queued, stable idempotency key = schedule/<occurrence-id>)
  |      UPDATE occurrence -> dispatched / run_id
  |  COMMIT   (occurrence + dispatch intent are now atomic)
  |  enqueue Procrastinate dispatch job for run_id (safe to repeat)
  v
dispatch worker -> agent POST /v1/runs with the run's stable key
```

A lost enqueue is safe: a reconciliation pass finds queued runs without a
dispatched agent run and enqueues the same logical dispatch again. The agent's
idempotency key ensures repeated HTTP submission returns the same logical run.
An occurrence is never represented by two logical runs.

## Retry ownership (avoid multiplying retries)

| Layer | Owns | Bound / rule |
| --- | --- | --- |
| Browser / manual API client | Retrying a failed UI request | No automatic duplicate POST; if retrying a run submission, reuse the same idempotency key |
| Platform dispatch job | Delivering an accepted run to the agent | Retry transport/5xx before durable acceptance using the same key; never create a second logical run |
| Agent wrapper | Retrying the handler after retryable failures | `execution_limits.max_attempts`, exponential backoff; leases + attempt tokens fence stale attempts |
| Agent HTTP/source clients | Retrying a single source request | Small bounded retries inside one attempt; count attempts/tools; do not retry non-idempotent writes |
| Model adapter | Retrying transient model provider errors | Bounded small retry count within one wrapper attempt; every call counted against `max_model_calls`; no infinite retry loops |

Configure only one layer to handle a given failure class where practical. The
wrapper's attempt count is the outer bound; nested retries must stay small and
counted so total work stays bounded.

## Stalled worker recovery and fencing

- The agent wrapper gives each attempt a lease and a fresh attempt token.
  Heartbeats extend the lease. Expired leases can be re-claimed as a new attempt.
- Completing, failing, checkpointing, and progress writes require the current
  token. A superseded attempt is fenced and cannot publish over a newer attempt.
- On restart, the wrapper recovers queued/retrying rows and runs whose lease has
  expired. Execution is at-least-once; handlers make state changes idempotent.
- The platform reconciles its run record against the agent's run status/result
  after outages, using the stored `agent_run_id`. Platform report publication and
  notification intent are committed atomically and keyed so reconciliation
  cannot duplicate them.

## Procrastinate

Procrastinate is the intended PostgreSQL-backed job library for platform
workers (dispatch, publication, notification delivery, reconciliation).
Before implementing against it, verify current official documentation for retries,
scheduling, locking, and stalled-worker recovery (Procrastinate 3.12 docs were
checked for existence at scaffold time; behavior was not depended on yet). Do
not build a parallel custom queue or lock service.
