# Architecture decisions and assumptions

## Decisions (initial defaults)

1. **Four repositories, one shared SDK.** Platform and agents import contract
   models from `agentic-sdk`. Local development uses editable path dependencies
   (`../agentic-sdk`); before production distribution, publish the SDK as a
   pinned package or build context. This keeps agents thin and contracts uniform.
2. **Python + FastAPI + Pydantic + JSON Schema.** Pydantic models are the
   source of truth; JSON Schema is generated/exported for agent configs and
   reports. OpenAPI documents HTTP endpoints.
3. **PostgreSQL + Procrastinate + small scheduler process.** Do not build a
   custom queue. Procrastinate 3.12 is the current chosen library; its retry,
   scheduling, locking and stalled-worker behavior must be verified against the
   current official docs before relying on it. Prefect is reserved for a concrete
   workflow-orchestration need and is not introduced alongside the queue.
4. **Wrapper store uses SQLAlchemy async models.** Tests use SQLite files;
   Compose points agents at PostgreSQL. The scaffold uses `create_all`; versioned
   wrapper migrations are required before production.
5. **At-least-once execution with fencing.** Work may run more than once after a
   crash. Every attempt gets a new token/lease; stale attempts cannot publish
   results or write checkpoints. State changes are idempotent.
6. **Report publication is separate from delivery.** Report persistence and
   notification intent go in one database transaction; a Telegram failure must
   never rerun the agent. Delivery is at-least-once, never claimed exactly-once.
7. **Authenticate by default.** OIDC is preferred; local auth bypass is
   explicitly restricted to development/test. Agent APIs and PostgreSQL are only
   on the private Docker network.
8. **Server-rendered mobile pages.** Trusted Jinja templates render structured
   data and sanitized Markdown; agent HTML/JavaScript is never executed. No
   separate mobile app or Mini App is required initially.
9. **Single machine, Docker Compose, Caddy.** Avoid extra infrastructure until
   evidence justifies it. Pin image versions/digests and use backward-compatible
   expand/contract migrations for rollback.

10. **Agent type and service instance are separate.** `agent_types` holds one
    implementation/manifest per agent repository. `services` holds configured
    instances with their own ID, config revisions, schedules, runs, reports,
    Telegram bot, and notification settings. One agent container can serve many
    instances; run submissions carry both the resolved config snapshot and
    `instance_id`, and agent-local dedup/checkpoints are scoped by instance.
    Deploying a second copy of an agent image with its own database remains
    possible later without changing the platform contract.

## Assumptions that are not yet verified

- Remote server OS, shell access, Docker availability, disk, backup destination,
  and whether the host is publicly reachable or needs a tunnel are unknown.
- No domain, DNS, OIDC provider, or Telegram bot identities have been chosen.
- The school LLM endpoint may differ from OpenAI's API; its actual protocol and
  capabilities (Chat Completions vs Responses, structured output, streaming,
  tool calling) have not been probed. Use a dummy model and example profiles
  until that is verified; never paste secrets in chat.
- Example profiles in `agentic-job-scout` and `agentic-research-radar` are
  placeholders, not personal preferences.
- Docker image builds and live PostgreSQL migrations were not run during the
  scaffold because the local Docker daemon was not running.

## Open questions to answer when available

1. Server OS/access and Docker setup.
2. Public reachability/DNS or tunnel plan.
3. School endpoint URL, model name, and supported API features (secrets only in
   mounted files).
4. Preferred OIDC provider or local auth alternative.
5. Real job criteria and research interests.
6. Telegram bot usernames and where bot tokens will be stored.
