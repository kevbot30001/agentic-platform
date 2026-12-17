# Troubleshooting runbook

Run commands from `agentic-platform/` unless noted.

## First checks

```bash
docker compose --env-file .env ps
docker compose --env-file .env logs --tail=100 platform
docker compose --env-file .env exec postgres pg_isready -U "$POSTGRES_USER"
curl -fsS http://localhost:8000/health/ready   # inside network, or via domain
```

## Common symptoms

| Symptom | Likely cause | Action |
| --- | --- | --- |
| `compose config` complains about missing variables | `.env` missing or placeholders unset | Copy `.env.example` to `.env`, fill all passwords, rerun `make config` |
| `platform` restarts, DB errors | Postgres not ready, wrong password/DSN, volume permissions | Check `postgres` health/logs; verify `.env`; recreate only with care (init script runs once) |
| Migration fails on startup | Bad `AGENTIC_DATABASE_URL`, role permission, SQL error | Run `docker compose exec platform python -m agentic_platform.migrate`; inspect log; restore from backup if needed |
| API/pages return 401 | Auth is fail-closed and OIDC/session support is not wired yet | Expected in scaffold; only use `AGENTIC_AUTH_MODE=disabled-local` locally with `AGENTIC_ENVIRONMENT=development` |
| Domain API returns 501 | Route is scaffolded but not implemented | Expected; implement platform domain services next |
| Agent `/health/ready` returns 503 | Agent cannot reach its PostgreSQL database or row is missing | Check agent DB role/DSN/password; check Postgres health |
| Run stays `queued` | Platform dispatcher not implemented yet, or worker not running | Check platform logs and worker processes; for direct wrapper tests check agent logs |
| Cancel returns 202 but run still `running` briefly | Acceptance is separate from confirmed termination | Poll `GET /v1/runs/{id}`; a cooperative handler stops shortly; check agent logs if stuck |
| Run fails `contract_validation_failed` | Handler returned invalid report fields or wrong `run_id` | Read `error.details[].field` in run status; fix handler output |
| Stale worker suspected | Lease expired, new attempt took over | Do not edit state manually; check wrapper logs and attempt token/lease logic; old attempt is fenced |
| Caddy cannot get certificate | DNS not pointing to host, ports 80/443 blocked | Fix A/AAAA record and firewall; inspect `caddy` logs |
| Telegram recap missing | Bot token file missing, user not paired, notifications suppressed, or outbox pending/ambiguous | Verify binding row, `notify_on`, token file permissions, outbox status; remember ambiguous sends may duplicate on retry |
| Missed schedule not caught up | Scheduler/recovery not implemented yet | Expected in scaffold; verify `schedule_occurrences` once implemented |
| Host completely unreachable | Machine/network outage | External uptime check must alert; a service on the host cannot |

## Useful internal checks

```bash
# From platform container to a private agent (no public route needed)
docker compose --env-file .env exec platform \
  python -c "import urllib.request; print(urllib.request.urlopen('http://dummy-agent:8080/v1/manifest').read()[:200])"

# Confirm report template tests/escaping
cd agentic-platform && uv run pytest tests/test_schemas.py
```

## Recovery rules of thumb

- Never make a second logical run to "retry" an accepted one; reuse the stable
  idempotency key and reconcile status/result.
- Do not delete volumes to fix startup errors until a backup is verified.
- Restore procedures live in `backup-restore.md`; test restores on purpose.
- Record what changed, how it was verified, and remaining limitations whenever a
  scaffold stage is completed.
