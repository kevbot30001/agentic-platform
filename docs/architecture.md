# Architecture

## Boundaries

```
                     Internet
                        |
                     [ Caddy ]  HTTPS, public entry point only
                        |
             +----------+-----------+
             |                      |
      [ dashboard / API ]     (never routed to agents)
             |
      [ platform service ]  services/instances, config revisions, runs, schedules,
             |              reports, feedback, notifications, auth
             |  private Docker network
   +---------+---------+---------------------------+
   |                   |                           |
[ dummy-agent ]  [ job-scout ]            [ research-radar ]
   |                   |                           |
   +---------+---------+---------------------------+
             |
       [ PostgreSQL ]  one server, separate database + role per owner
      platform | dummy | job_scout | research_radar
```

## Agent types and service instances

The implementation and the configured copy are different things:

```
agent type: research-radar              (one image, manifest, private API)
  |
  +-- service instance: research-radar-theory
  |     config revision 2, weekly schedule, @theory_radar_bot
  |
  +-- service instance: research-radar-general
        config revision 5, daily schedule, @ai_radar_bot
```

- `agent_types` stores the manifest, implementation version, contract version,
  and image reference/digest.
- `services` stores configured instances: `id` (e.g. `research-radar-theory`),
  `agent_type` (e.g. `research-radar`), endpoint, display name, status.
- Config revisions, runs, schedules, reports, feedback feed, Telegram pairing
  and bot bindings, and notification outbox entries are keyed by the service
  instance ID, so two instances of the same agent cannot overwrite each other.
- One running agent container can serve multiple instances. Each run carries
  its resolved config snapshot and `instance_id`; the agent scopes its local
  dedup/checkpoint state by `instance_id`.
- Item IDs are stable per real-world item (for example a paper), while reports
  and their inclusion of items are per instance. Feedback on an item is shared
  by item identity.
- If stronger isolation is needed later, the same agent image can be deployed
  again with a separate database and registered as another agent type or
  endpoint; the platform contract does not change.


- **Platform owns:** agent type registration, configured service instances,
  immutable per-instance config revisions, schedules and missed-run policy,
  durable dispatch, run tracking, report publication, notification delivery,
  authentication, feedback, and visibility.
- **Agent wrapper (SDK) owns:** request validation, durable run acceptance,
  background execution, idempotency, execution limits, progress/status,
  cancellation, checkpoints, and result validation.
- **Agent implementation owns:** collecting from sources, service-specific
  deduplication/state, model/tool calls, ranking/evaluation, and producing the
  structured report. It does not implement Telegram, public pages, or scheduling.

## Manual run flow (target behavior; platform handlers are scaffold stubs)

```
user/API ──POST run──> platform
                       | authenticate + validate config revision
                       | insert run(row=queued) + occurrence/dispatch intent in one DB txn
                       | enqueue dispatch job (stable run id + idempotency key)
                       v
                    worker ──POST /v1/runs──> agent wrapper
                                              | durable accept -> 202
                                              | background handler -> report
                                              | validate report -> succeeded
                       <──GET status/result───┘
                       |
                       | persist report + notification_outbox intent in one txn
                       v
               report page /reports/{id} <── Telegram worker ── bot recap + URL button
```

## Run status ownership and reconciliation (planned)

- The **agent wrapper** is authoritative for an agent run's attempt, state, and
  validated result. Its lease/token fencing protects against stale workers.
- The **platform** is authoritative for the platform run, report publication,
  and notifications. It records `agent_run_id` and reconciles using the agent's
  `GET /v1/runs/{id}` and `/result` endpoints. Reconciliation is idempotent and
  uses the original idempotency key; it never invents a new logical run to "retry"
  an accepted one.
- Startup recovery, missed schedules, report reconciliation, and pending
  notification retries are separate jobs so one failure does not cascade.

## Persistence and isolation

- One PostgreSQL server initially; separate databases and login roles for
  `agentic_platform`, `agentic_dummy`, `agentic_job_scout`, and
  `agentic_research_radar`. The init script revokes public connect access.
- Each agent owns its schema/migrations; an agent never receives the platform
  or another agent's credentials.
- Large artifacts will live on persistent volumes with metadata/checksums in
  PostgreSQL, replaceable later with object storage.
- Restart recovery is not a backup; see `backup-restore.md`.

## Scaffold status

| Area | State |
| --- | --- |
| Contracts, state machine, report validation | Implemented in SDK with tests |
| Agent wrapper endpoints, idempotency, retries, cancellation, leases, fencing | Implemented in SDK with tests |
| Dummy agent fixed report | Implemented |
| Platform health, route contract, multi-instance schemas, DB migration, templates | Scaffolded and tested where implemented |
| Compose, Caddy, DB init, CI, Make targets | Scaffolded; Compose config validated |
| Platform domain services, Procrastinate workers, scheduler, Telegram, OIDC | Planned |
| Job Scout / Research Radar real sources and model logic | Planned; placeholder returns a valid `partial` report with warning |

## Repo-level docs

- `agentic-sdk/docs/agent-contract.md`
- `agentic-sdk/docs/report-contract.md`
- `agentic-platform/docs/scheduling.md`
- `agentic-platform/docs/configuration.md`
- `agentic-platform/docs/notifications.md`
- `agentic-platform/docs/operations.md`
