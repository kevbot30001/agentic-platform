# Operations: deployment, network, recovery, and visibility

## Network and HTTPS

```
Internet ──443/80──> Caddy ──> platform:8000
                              (public pages + authenticated API)
Caddy does NOT route: /v1 agents, Postgres, internal worker endpoints
```

- Only Caddy publishes host ports (`80`, `443`). Platform, agents, and PostgreSQL
  stay on the internal Compose network.
- Required DNS: an A/AAAA record for `AGENTIC_DOMAIN` pointing at the host. Caddy
  obtains and renews HTTPS certificates automatically.
- If the host is not publicly reachable, use a tunnel/reverse proxy (for example
  Cloudflare Tunnel or Tailscale) that terminates TLS and forwards only to the
  platform/Caddy entry point. Never expose agent APIs or PostgreSQL through it.
- Open host firewall ports 80/443 only; do not publish 5432, 8000, or 8080.

## First deployment

1. Install Docker Engine + Compose plugin; enable Docker at boot.
2. Clone the four repositories as siblings in one workspace directory.
3. Copy `agentic-platform/.env.example` to `.env`; replace every
   `replace-with-*` value with strong secrets. Restrict permissions (`chmod 600`).
4. Put secret files (model keys, Telegram bot tokens, OIDC secret) under
   `deploy/secrets/` mounted at `/run/secrets`. Do not commit them.
5. Pin deployed image versions or digests (record digest after first pull/build).
6. Validate and start:

```bash
make config
make dev        # or: docker compose --env-file .env -f compose.yaml up -d --build
```

`platform` runs `python -m agentic_platform.migrate` before starting Uvicorn;
database readiness is enforced with Postgres healthchecks. PostgreSQL init
creates isolated databases/roles for platform, dummy agent, Job Scout, and
Research Radar.

## Restart and recovery behavior

- Docker services use `restart: unless-stopped`; enable the Docker service at
  boot. Postgres data lives on a named volume.
- Startup waits for Postgres readiness; migrations are idempotent.
- Agent wrappers recover queued/retrying rows and expired-lease running rows at
  startup, with attempt-token fencing.
- **Planned:** scheduler missed-run handling (coalesce/skip), report
  reconciliation, and notification outbox retries. They are not implemented yet.

## Observability

Structured logs should include `service`, `run_id`, `attempt`, and `request_id`
(the SDK already emits request IDs and run/attempt fields in wrapper logs;
platform structured logging is planned). Track queue age, stale workers, failed
runs, source failures, report publication, notification failures, DB/storage
health, and last successful collection.

A service on a failed host cannot alert about that outage. Configure an
**external** uptime check (outside this machine) against
`https://<domain>/health/live` (or a dedicated public health URL) with alerting.
Do not use a self-hosted-only checker as the only outage alarm.

## Upgrades and rollback

- Tag and pin images/digests; avoid floating `latest` in deployment records.
- Take a backup before upgrades. Apply backward-compatible expand migrations,
  deploy new images, verify health and a dummy run, then remove old fields later.
- Roll back by redeploying the previous pinned image only while the database
  schema remains compatible. Never roll back destructive migrations blindly.

## Agent safety limits

- Agent containers get limited credentials (only their own database DSN) and no
  deployment credentials; never mount the Docker socket into agents.
- Resource limits are set on agent services in Compose (CPU/memory); adjust per
  measured need.
- Fetched web/paper content is untrusted data: it cannot change system
  instructions, credentials, permissions, or deployment behavior.
- Execution limits bound duration, model calls, tool calls, and artifact size
  even with abundant tokens.
- Do not auto-submit job applications or send outreach; those need a separate,
  explicitly authorized design.
