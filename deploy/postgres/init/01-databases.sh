#!/bin/sh
set -eu

# Runs once on first PostgreSQL initialization. Creates one role and database per
# logical owner so an agent cannot read the platform database or another agent's data.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname postgres \
  --set=platform_pw="$AGENTIC_PLATFORM_DB_PASSWORD" \
  --set=dummy_pw="$AGENTIC_DUMMY_DB_PASSWORD" \
  --set=job_scout_pw="$AGENTIC_JOB_SCOUT_DB_PASSWORD" \
  --set=research_radar_pw="$AGENTIC_RESEARCH_RADAR_DB_PASSWORD" <<'EOSQL'
SELECT format('CREATE ROLE agentic_platform LOGIN PASSWORD %L', :'platform_pw')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentic_platform') \gexec
SELECT format('CREATE ROLE agentic_dummy LOGIN PASSWORD %L', :'dummy_pw')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentic_dummy') \gexec
SELECT format('CREATE ROLE agentic_job_scout LOGIN PASSWORD %L', :'job_scout_pw')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentic_job_scout') \gexec
SELECT format('CREATE ROLE agentic_research_radar LOGIN PASSWORD %L', :'research_radar_pw')
WHERE NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'agentic_research_radar') \gexec

SELECT 'CREATE DATABASE agentic_platform OWNER agentic_platform'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'agentic_platform') \gexec
SELECT 'CREATE DATABASE agentic_dummy OWNER agentic_dummy'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'agentic_dummy') \gexec
SELECT 'CREATE DATABASE agentic_job_scout OWNER agentic_job_scout'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'agentic_job_scout') \gexec
SELECT 'CREATE DATABASE agentic_research_radar OWNER agentic_research_radar'
WHERE NOT EXISTS (SELECT FROM pg_database WHERE datname = 'agentic_research_radar') \gexec

REVOKE ALL ON DATABASE agentic_platform FROM PUBLIC;
REVOKE ALL ON DATABASE agentic_dummy FROM PUBLIC;
REVOKE ALL ON DATABASE agentic_job_scout FROM PUBLIC;
REVOKE ALL ON DATABASE agentic_research_radar FROM PUBLIC;

GRANT CONNECT, TEMPORARY ON DATABASE agentic_platform TO agentic_platform;
GRANT CONNECT, TEMPORARY ON DATABASE agentic_dummy TO agentic_dummy;
GRANT CONNECT, TEMPORARY ON DATABASE agentic_job_scout TO agentic_job_scout;
GRANT CONNECT, TEMPORARY ON DATABASE agentic_research_radar TO agentic_research_radar;
EOSQL
