# Platform HTTP API contract

Base path: `/api/v1`. All `/api/v1/*` routes are authenticated by default and
currently return `501 not_implemented` in this scaffold after request validation.
Health routes are public. OpenAPI is served at `/docs` when docs are enabled.

## Conventions

- **Agent type vs service instance:** Paths use `{id}` / `service_id` for a
  configured service instance (for example `research-radar-theory`). The
  implementation type (`research-radar`) is returned separately as
  `agent_type`. Multiple instances may share one agent type, each with its own
  config revisions, schedules, runs, reports, bot, and notification settings.
- **Authentication:** Fail closed. Production is intended to use an existing OIDC
  provider with secure, persistent cookie sessions and CSRF protection for
  state-changing browser actions. `AGENTIC_AUTH_MODE=disabled-local` is allowed
  only when `AGENTIC_ENVIRONMENT` is `development` or `test`.
- **Authorization:** All authenticated users in this personal deployment share
  one owner role initially; Telegram commands use the same authorization rules.
- **Identifiers:** Platform resources (`runs`, `reports`, `schedules`) use UUID
  strings. Stable item IDs are service-namespaced text such as
  `job-scout:greenhouse:123`. Agent-internal logical run IDs are distinct from
  platform run IDs and are stored as `agent_run_id`.
- **Timestamps:** RFC 3339 / ISO 8601 in UTC, always timezone-aware. SQL stores
  `timestamptz`.
- **Pagination:** List endpoints accept `limit` (1–100, default 20) and opaque
  `cursor`. Responses are `{ "items": [...], "next_cursor": "…" | null,
  "has_more": false }`. Default ordering is newest first by the resource's
  primary timestamp, with ID as a tiebreaker.
- **Concurrency:** Config updates require `expected_revision` (`0` creates the
  first revision) on the specific service instance. A mismatch returns
  `409 config_revision_conflict` without writing. Schedule updates require
  `expected_version`; mismatch returns `409`. Runs always pin a config revision
  snapshot for their instance.
- **Errors:** The same envelope as the agent contract: `code`, `message`,
  `retryable`, `request_id`, `details` with field paths. Every response has
  `X-Request-ID`.

## Routes

| Method | Path | Purpose | Request / response notes |
| --- | --- | --- | --- |
| GET | `/health/live` | Liveness | Public; `{"status":"ok"}` |
| GET | `/health/ready` | Readiness | Public; checks DB; 503 `not_ready` when unavailable |
| GET | `/api/v1/services` | Service instance listing/status | Paginated `ServiceSummary` with `id` (instance) and `agent_type` |
| GET | `/api/v1/services/{id}/config` | Latest config revision | `ConfigRevisionResponse`; `{id}` is the service instance ID |
| PUT | `/api/v1/services/{id}/config` | Create immutable revision | `ConfigUpdateRequest` with `expected_revision`, `config`, `source`, `note`; validates against agent schema |
| POST | `/api/v1/services/{id}/runs` | Manual run submission | `RunCreateRequest` → 202 `RunRead`; optional caller idempotency key; server generates one otherwise |
| GET | `/api/v1/runs/{id}` | Run inspection | `RunRead` |
| POST | `/api/v1/runs/{id}/cancel` | Request cancellation | 202 with updated `RunRead`; acceptance ≠ confirmed termination |
| GET | `/api/v1/schedules` | List schedules | Paginated `ScheduleRead` |
| POST | `/api/v1/schedules` | Create schedule | `ScheduleCreateRequest` → 201 `ScheduleRead` |
| GET | `/api/v1/schedules/{id}` | Inspect schedule | `ScheduleRead` |
| PUT | `/api/v1/schedules/{id}` | Update schedule | `ScheduleUpdateRequest` with `expected_version` |
| POST | `/api/v1/schedules/{id}/pause` | Pause schedule | `ScheduleRead` with `paused_at` |
| POST | `/api/v1/schedules/{id}/resume` | Resume schedule | `ScheduleRead` |
| DELETE | `/api/v1/schedules/{id}` | Soft-delete schedule | 204 |
| GET | `/api/v1/reports` | Report archive | Paginated `ReportSummary`; filter by `service_id` (instance); each summary includes `agent_type` |
| GET | `/api/v1/reports/{id}` | Structured report | `ReportDetail` wrapping the validated `ReportEnvelope` and authenticated URL |
| POST | `/api/v1/items/{id}/feedback` | Item feedback | `ItemFeedbackRequest` (`neutral`, `saved`, `dismissed`, `relevant`, `not_relevant`) → `ItemFeedbackResponse` |

Human pages (server-rendered): `/` dashboard, `/reports`, `/reports/{id}` mobile
report, `/services`, `/runs`, `/schedules`, `/settings`, `/saved`, `/login`.
Report pages require authentication; an unpredictable URL is not access control.

## Status codes

- `200` OK, `201` created, `202` accepted (durable intent recorded, work pending)
- `204` deleted
- `400` unsupported contract version or unsupported operation
- `401` unauthenticated, `403` forbidden, `404` not found
- `409` conflicts: `config_revision_conflict`, `idempotency_conflict`,
  `run_not_cancellable`, `result_not_ready`, `run_not_successful`
- `422` request/config/operation validation errors with field details
- `501` scaffolded route not implemented yet
- `503` readiness failure

## Config YAML exchange (planned)

YAML export/import is intended for Git-based management: exports exclude
deployment settings and secrets and include agent preferences plus operating
policies; importing applies a new immutable revision through the same validation
and `expected_revision` check as the dashboard. Container restarts never write
config back from image files, so dashboard changes are not overwritten.
