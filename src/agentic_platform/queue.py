from __future__ import annotations

from uuid import UUID

import httpx
import procrastinate
from agentic_sdk.contracts import ReportEnvelope
from psycopg.types.json import Jsonb

from .services.core import connect, dsn, report_checksum
from .settings import Settings

settings = Settings.from_env()
app = procrastinate.App(connector=procrastinate.PsycopgConnector(conninfo=dsn(settings)))


@app.task(queue="dispatch", retry=procrastinate.RetryStrategy(max_attempts=10, exponential_wait=2))
async def dispatch_run(run_id: str) -> None:
    async with await connect(settings) as conn:
        row = await (
            await conn.execute(
                """
                SELECT r.*, s.endpoint FROM runs r JOIN services s ON s.id = r.service_id
                WHERE r.id = %s
                """,
                (UUID(run_id),),
            )
        ).fetchone()
    if row is None or row["state"] not in {"queued", "retrying"}:
        return
    submission = {
        "platform_run_id": run_id,
        "instance_id": row["service_id"],
        "operation": row["operation"],
        "config_revision": row["config_revision"],
        "config": row["config_snapshot"],
        "operation_input": row["operation_input"],
        "collection_window": row["collection_window"],
        "execution_limits": row["execution_limits"],
        "idempotency_key": row["idempotency_key"],
        "contract_version": row["agent_contract_version"],
    }
    async with httpx.AsyncClient(timeout=settings.agent_request_timeout_seconds) as client:
        response = await client.post(row["endpoint"] + "/v1/runs", json=submission)
        response.raise_for_status()
        if response.status_code != 202:
            raise RuntimeError(f"agent rejected run with HTTP {response.status_code}")
        agent_run_id = response.json()["run"]["run_id"]
    async with await connect(settings) as conn:
        async with conn.transaction():
            await conn.execute(
                """
                UPDATE runs SET state = 'running', agent_run_id = %s,
                    started_at = COALESCE(started_at, now()), updated_at = now()
                WHERE id = %s AND state IN ('queued', 'retrying')
                """,
                (agent_run_id, UUID(run_id)),
            )
            await reconcile_run.configure(connection=conn, schedule_in={"seconds": 2}).defer_async(
                run_id=run_id
            )


@app.task(queue="reconcile", retry=procrastinate.RetryStrategy(max_attempts=10, exponential_wait=2))
async def reconcile_run(run_id: str) -> None:
    async with await connect(settings) as conn:
        row = await (
            await conn.execute(
                """
                SELECT r.*, s.endpoint, s.agent_type FROM runs r
                JOIN services s ON s.id = r.service_id WHERE r.id = %s
                """,
                (UUID(run_id),),
            )
        ).fetchone()
    if row is None or row["state"] in {"succeeded", "failed", "cancelled", "timed_out"}:
        return
    if not row["agent_run_id"]:
        await dispatch_run.defer_async(run_id=run_id)
        return
    async with httpx.AsyncClient(timeout=settings.agent_request_timeout_seconds) as client:
        status_response = await client.get(row["endpoint"] + f"/v1/runs/{row['agent_run_id']}")
        status_response.raise_for_status()
        status = status_response.json()
        agent_state = status["state"]
        if agent_state == "succeeded":
            result_response = await client.get(
                row["endpoint"] + f"/v1/runs/{row['agent_run_id']}/result"
            )
            result_response.raise_for_status()
            report = ReportEnvelope.model_validate(result_response.json()["report"])
            if report.run_id != row["agent_run_id"]:
                raise ValueError("agent result run ID mismatch")
        else:
            report = None
    if agent_state in {"queued", "running", "retrying"}:
        await reconcile_run.configure(schedule_in={"seconds": 3}).defer_async(run_id=run_id)
        return
    async with await connect(settings) as conn:
        async with conn.transaction():
            locked = await (
                await conn.execute(
                    "SELECT state FROM runs WHERE id = %s FOR UPDATE", (UUID(run_id),)
                )
            ).fetchone()
            if locked is None or locked["state"] in {
                "succeeded",
                "failed",
                "cancelled",
                "timed_out",
            }:
                return
            if report is not None:
                report_row = await (
                    await conn.execute(
                        """
                        INSERT INTO reports
                            (run_id, service_id, schema_version, outcome, title, recap,
                             envelope, checksum_sha256)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                        ON CONFLICT (run_id, revision) DO UPDATE SET run_id = EXCLUDED.run_id
                        RETURNING id
                        """,
                        (
                            UUID(run_id),
                            row["service_id"],
                            report.schema_version,
                            report.outcome.value,
                            report.title,
                            report.recap,
                            Jsonb(report.model_dump(mode="json")),
                            report_checksum(report),
                        ),
                    )
                ).fetchone()
                for position, item in enumerate(report.items):
                    await conn.execute(
                        """
                        INSERT INTO items
                            (id, agent_type, item_type, title, source_url, data)
                        VALUES (%s, %s, %s, %s, %s, %s)
                        ON CONFLICT (id) DO UPDATE SET
                            title = EXCLUDED.title, source_url = EXCLUDED.source_url,
                            data = EXCLUDED.data, last_seen_at = now(), updated_at = now()
                        """,
                        (
                            item.id,
                            row["agent_type"],
                            item.type,
                            item.title,
                            str(item.source_url),
                            Jsonb(item.model_dump(mode="json")),
                        ),
                    )
                    await conn.execute(
                        """
                        INSERT INTO report_items (report_id, item_id, position)
                        VALUES (%s, %s, %s) ON CONFLICT DO NOTHING
                        """,
                        (report_row["id"], item.id, position),
                    )
            await conn.execute(
                """
                UPDATE runs SET state = %s, attempt = %s, error = %s,
                    updated_at = now(), finished_at = now(), last_reconciled_at = now()
                WHERE id = %s
                """,
                (
                    agent_state,
                    status.get("attempt", 0),
                    Jsonb(status["error"]) if status.get("error") else None,
                    UUID(run_id),
                ),
            )


@app.periodic(cron="* * * * *")
@app.task(queue="reconcile", lock="recover-active-runs")
async def recover_active_runs(timestamp: int) -> None:
    del timestamp
    async with await connect(settings) as conn:
        rows = await (
            await conn.execute(
                "SELECT id, state FROM runs WHERE state IN ('queued', 'retrying', 'running')"
            )
        ).fetchall()
    for row in rows:
        task = dispatch_run if row["state"] in {"queued", "retrying"} else reconcile_run
        await task.defer_async(run_id=str(row["id"]))
