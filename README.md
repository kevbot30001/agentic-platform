# agentic-platform

The platform owns service registration, immutable configuration revisions,
scheduling and missed-run policy, durable dispatch, run tracking, report
publication, notification delivery, authentication, user feedback, and
operational visibility.

This repository is an **initial scaffold**. The public HTTP contract and
persistence model are defined, but most domain operations intentionally return
`501 not_implemented` until the platform services are built.

## Implemented in the scaffold

- FastAPI app with `/health/live` and database-backed `/health/ready`.
- Authenticated-by-default route skeleton for services, config revisions, runs,
  schedules, reports, and item feedback. All domain routes require a user unless
  the explicit development-only `AGENTIC_AUTH_MODE=disabled-local` is used.
- Pydantic request/response schemas and OpenAPI documentation.
- Scheduling contract validation for cron expressions, IANA timezones, misfire
  policy, overlap policy, limits, and notification triggers.
- PostgreSQL initial migration covering users/sessions, agent types, configured
  service instances, per-instance config revisions, runs, schedules/occurrences,
  reports/items/feedback, notification outbox, Telegram bots, and Telegram state.
- Agent type vs service instance separation: one agent image can back several
  configured instances (for example `research-radar-theory` and
  `research-radar-general`) with separate config revisions, schedules, reports,
  bots, and notification settings.
- Server-rendered Jinja templates and responsive CSS, including a mobile report
  template that escapes all agent-provided text and never executes agent HTML.
- Docker Compose with PostgreSQL, platform, dummy agent, Job Scout, Research
  Radar, and Caddy. Agent APIs and PostgreSQL are not published through Caddy.
- Database init script creating separate logical databases and roles for the
  platform, dummy agent, Job Scout, and Research Radar.
- Migration runner: `python -m agentic_platform.migrate`.

## Planned, not implemented yet

- Domain services and repositories behind the route stubs.
- Config revision optimistic concurrency, YAML import/export, and revision
  compatibility rules.
- Durable dispatch via Procrastinate, schedule occurrence claiming, misfire and
  overlap handling, stalled-job recovery, and reconciliation.
- Report publication with transactional notification outbox, Telegram bots and
  pairing, and delivery retries.
- OIDC login, persistent sessions, CSRF validation, and authorization.
- Worker/scheduler/notification processes (not started by Compose yet).

## Local commands

```bash
uv sync
make check          # ruff + format check + pytest
make contract-test  # API/schema/template contract tests
make config         # validate compose.yaml with example env values
make dev            # start Compose stack (requires a real .env)
```

For local setup, copy `.env.example` to `.env`, replace all placeholder
passwords, and place secret files under `deploy/secrets/` (mounted at
`/run/secrets`). Do not use `AGENTIC_AUTH_MODE=disabled-local` on a public host.

Each configured service instance can have its own non-secret preferences and
schedule, even when several instances use the same agent type (for example
`research-radar-theory` and `research-radar-general`).

## Contracts and docs

See `docs/` for architecture decisions, configuration and scheduling semantics,
notification reliability, operations, backups, and the troubleshooting runbook.
The agent-side HTTP contract lives in the sibling `agentic-sdk` repository.
