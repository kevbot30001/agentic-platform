# Backup and restore

Restart recovery handles crashed processes, not data loss. Backups must leave
the host.

## What to back up

- PostgreSQL logical dumps of every owned database:
  `agentic_platform`, `agentic_dummy`, `agentic_job_scout`,
  `agentic_research_radar` (custom format, compressed).
- Persistent artifact volumes once agents start writing large artifacts
  (metadata/checksums already live in PostgreSQL).
- Deployment files: `.env` and mounted secret files, stored encrypted in a
  password manager or secret backup, never in Git or plain chat.
- Caddy certificates are reproducible and do not need backup.

## Suggested schedule and retention

Example starting point (adjust to risk): daily logical dumps kept 14 days,
weekly kept 8 weeks, encrypted and copied to a different provider/machine.
Verify checksums and test a restore regularly.

## Backup commands

From `agentic-platform/` with the stack running (adjust dates as needed):

```bash
mkdir -p ../backups
docker compose --env-file .env exec -T postgres \
  pg_dump -U "$POSTGRES_USER" -Fc agentic_platform > ../backups/agentic_platform-$(date +%F).dump
docker compose --env-file .env exec -T postgres \
  pg_dump -U "$POSTGRES_USER" -Fc agentic_dummy > ../backups/agentic_dummy-$(date +%F).dump
docker compose --env-file .env exec -T postgres \
  pg_dump -U "$POSTGRES_USER" -Fc agentic_job_scout > ../backups/agentic_job_scout-$(date +%F).dump
docker compose --env-file .env exec -T postgres \
  pg_dump -U "$POSTGRES_USER" -Fc agentic_research_radar > ../backups/agentic_research_radar-$(date +%F).dump
sha256sum ../backups/*.dump > ../backups/SHA256SUMS
```

Copy the backups and checksums off-host, encrypted. The commands above read
environment values from your shell; prefer a dedicated backup script/service with
limited access to the backups directory in production.

## Restore procedure

1. Stop platform, agents, and workers so no writer is active.
2. On a fresh PostgreSQL volume, start PostgreSQL once so
   `deploy/postgres/init/01-databases.sh` creates the roles and databases (it only
   runs on first initialization). Use the same role passwords or rotate them
   deliberately.
3. Restore each database in dependency order (`platform`, then agents):

```bash
docker compose --env-file .env exec -T postgres \
  pg_restore -U "$POSTGRES_USER" -d agentic_platform --clean --if-exists < ../backups/agentic_platform-YYYY-MM-DD.dump
```

4. Restore artifact volumes from their backup if present.
5. Start platform and agents; run migrations to confirm schema version.
6. Verify: `/health/ready`, a dummy agent run, report page access, absence of
   pending notification storms, and expected row counts.

## Expected recovery limits

- **RPO:** data written since the last successful off-host backup (for daily
  backups, up to about 24 hours). Increase frequency if unacceptable.
- **RTO:** time to recreate roles/volumes and restore dumps/artifacts; measure on
  the real host. No production RTO has been measured yet.
- Backup restoration has not yet been exercised against a real host in this
  scaffold; it is a required verification step before relying on the deployment.
