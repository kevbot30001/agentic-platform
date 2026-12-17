# Configuration model

Four distinct layers; never mix them in one exported blob.

| Layer | Examples | Where it lives |
| --- | --- | --- |
| Deployment settings | ports, hostnames, volume paths, service addresses | Compose/env (`.env` for bootstrap only) |
| Secrets | DB passwords, bot tokens, model keys, OIDC secret | Mounted secret files under `/run/secrets` (or secret manager) |
| Agent preferences | topics, job criteria, ranking preferences | Service `config.schema.json` + config revisions in `agentic_platform.config_revisions` |
| Operating policies | schedules, limits, retries, notifications | Platform schedule/run policy tables |

## Multiple instances of one agent type

One deployed agent type (code/image) can back multiple configured service
instances. For example:

```
agent type: research-radar
  instance research-radar-theory
    config: my specific research domain
    schedule: weekly
    telegram bot: @theory_radar_bot
  instance research-radar-general
    config: general AI/ML interests
    schedule: daily
    telegram bot: @ai_radar_bot
```

Each instance gets its own config revisions, schedule(s), run history, reports,
notification settings, and pairing/bindings. The agent container is shared: the
platform sends the resolved config snapshot and `instance_id` with every run,
and the agent scopes its checkpoints/dedup state by `instance_id`.

In platform data, `agent_types.agent_type` is the agent implementation
(`research-radar`) and `services.id` is the configured instance
(`research-radar-theory`). API paths continue to say `service_id`/`{id}` for
the instance.

## Secrets

Secrets never appear in config exports, source control, logs, reports, or normal
API responses. Compose mounts `deploy/secrets/` read-only at `/run/secrets`;
`.env` is for local Compose bootstrap and must be chmod 600 and gitignored.

## Revisions and concurrency

- Every config change creates an immutable `config_revisions` row for that
  service instance (`service_id`, `revision`, `config`, `source`, `created_at`).
  Two instances of the same agent type have independent revision sequences.
- `PUT /api/v1/services/{id}/config` requires `expected_revision` (`0` for first
  revision). A mismatch returns `409 config_revision_conflict`; no write occurs.
- A run pins `config_revision` and stores the resolved non-secret snapshot. Later
  edits never change an existing run's snapshot. The run also records image
  version/digest, contract/SDK version, prompt version, model identifier/metadata,
  and collection window (schema columns exist; service logic is planned).
- Container restarts must never overwrite database config with files baked into
  an image. Image files are only defaults/examples.

## YAML import/export

- Export includes agent preferences and operating policies for one service
  instance, never secrets or deployment settings.
- Import validates against the agent type's `config_schema` and applies a **new
  revision** to that service instance atomically; it never silently replaces
  dashboard edits. Two instances of the same agent type can be imported
  separately.
- Schedule policy YAML follows the schema in `scheduling.md`.

## Compatibility and migration behavior

- Contract version (`contract_version`) governs the agent HTTP/report envelope.
  Unsupported versions fail clearly with `unsupported_contract_version`.
- Config schema version (`config_schema_version` in the manifest, `$id` in the
  schema) governs preferences. Additive optional fields with safe defaults are
  backward compatible; removals/renames/incompatible type changes require a new
  schema version.
- On a breaking config schema change, the agent either keeps an adapter for the
  previous revision or the platform performs an explicit migration producing a
  new revision. Old runs remain pinned to their original config snapshot and
  image digest, so they stay reproducible.
- Database migrations are versioned SQL files (`migrations/`) and should be
  expand/contract: add columns/tables first, deploy compatible code, remove old
  fields later. Keep the previous image deployable for rollback.
