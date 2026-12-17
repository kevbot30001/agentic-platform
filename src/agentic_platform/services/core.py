from __future__ import annotations

import base64
import hashlib
import json
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import httpx
import psycopg
from agentic_sdk.contracts import ErrorCode, Manifest, ReportEnvelope
from agentic_sdk.validation import json_schema_errors
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from sqlalchemy.engine import make_url

from ..api.schemas import (
    ConfigRevisionResponse,
    Page,
    ReportDetail,
    ReportSummary,
    RunCreateRequest,
    RunRead,
)
from ..domain.errors import PlatformError
from ..settings import Settings


def dsn(settings: Settings) -> str:
    url = make_url(settings.database_url)
    if not url.drivername.startswith("postgresql"):
        raise RuntimeError("platform domain services require PostgreSQL")
    return url.set(drivername="postgresql").render_as_string(hide_password=False)


async def connect(settings: Settings) -> psycopg.AsyncConnection:
    return await psycopg.AsyncConnection.connect(dsn(settings), row_factory=dict_row)


def run_read(row: dict[str, Any]) -> RunRead:
    return RunRead(
        id=row["id"],
        service_id=row["service_id"],
        agent_type=row["agent_type"],
        operation=row["operation"],
        state=row["state"],
        cancel_requested=row["cancel_requested"],
        config_revision=row["config_revision"],
        agent_run_id=row["agent_run_id"],
        result_available=row["state"] == "succeeded",
        error=row["error"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        started_at=row["started_at"],
        finished_at=row["finished_at"],
    )


def config_read(row: dict[str, Any]) -> ConfigRevisionResponse:
    return ConfigRevisionResponse(
        service_id=row["service_id"],
        revision=row["revision"],
        config=row["config"],
        source=row["source"],
        note=row["note"],
        created_at=row["created_at"],
    )


async def register_service(
    settings: Settings, *, service_id: str, agent_type: str, display_name: str
) -> dict[str, Any]:
    endpoint = settings.agent_endpoints.get(agent_type)
    if not endpoint:
        raise PlatformError(400, ErrorCode.INVALID_REQUEST, "agent type is not configured")
    try:
        async with httpx.AsyncClient(timeout=settings.agent_request_timeout_seconds) as client:
            response = await client.get(endpoint + "/v1/manifest")
            response.raise_for_status()
            manifest = Manifest.model_validate(response.json())
    except (httpx.HTTPError, ValueError) as exc:
        raise PlatformError(
            503, ErrorCode.SERVICE_UNAVAILABLE, "agent manifest unavailable"
        ) from exc
    if manifest.service_id != agent_type:
        raise PlatformError(409, ErrorCode.INVALID_REQUEST, "agent manifest type mismatch")
    async with await connect(settings) as conn:
        async with conn.transaction():
            await conn.execute(
                """
                INSERT INTO agent_types
                    (agent_type, display_name, implementation_version, contract_version, manifest)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (agent_type) DO UPDATE SET
                    implementation_version = EXCLUDED.implementation_version,
                    contract_version = EXCLUDED.contract_version,
                    manifest = EXCLUDED.manifest,
                    updated_at = now()
                """,
                (
                    agent_type,
                    display_name,
                    manifest.implementation_version,
                    manifest.contract_version,
                    Jsonb(manifest.model_dump(mode="json")),
                ),
            )
            existing = await (
                await conn.execute("SELECT id FROM services WHERE id = %s", (service_id,))
            ).fetchone()
            if existing:
                raise PlatformError(
                    409, ErrorCode.IDEMPOTENCY_CONFLICT, "service ID already exists"
                )
            await conn.execute(
                """
                INSERT INTO services (id, agent_type, display_name, endpoint)
                VALUES (%s, %s, %s, %s)
                """,
                (service_id, agent_type, display_name, endpoint),
            )
    return {"id": service_id, "agent_type": agent_type, "display_name": display_name}


async def latest_config(settings: Settings, service_id: str) -> ConfigRevisionResponse:
    async with await connect(settings) as conn:
        row = await (
            await conn.execute(
                "SELECT * FROM config_revisions WHERE service_id = %s "
                "ORDER BY revision DESC LIMIT 1",
                (service_id,),
            )
        ).fetchone()
    if row is None:
        raise PlatformError(404, ErrorCode.NOT_FOUND, "configuration not found")
    return config_read(row)


async def put_config(
    settings: Settings,
    service_id: str,
    *,
    expected_revision: int,
    config: dict[str, Any],
    source: str,
    note: str | None,
) -> ConfigRevisionResponse:
    async with await connect(settings) as conn:
        async with conn.transaction():
            service = await (
                await conn.execute(
                    """
                    SELECT s.id, a.manifest FROM services s
                    JOIN agent_types a ON a.agent_type = s.agent_type
                    WHERE s.id = %s FOR UPDATE OF s
                    """,
                    (service_id,),
                )
            ).fetchone()
            if service is None:
                raise PlatformError(404, ErrorCode.NOT_FOUND, "service not found")
            manifest = Manifest.model_validate(service["manifest"])
            errors = json_schema_errors(config, manifest.config_schema, prefix="config")
            if errors:
                raise PlatformError(
                    422,
                    ErrorCode.INVALID_CONFIGURATION,
                    "configuration does not satisfy the agent schema",
                    details=errors,
                )
            current = await (
                await conn.execute(
                    "SELECT COALESCE(MAX(revision), 0) AS revision "
                    "FROM config_revisions WHERE service_id = %s",
                    (service_id,),
                )
            ).fetchone()
            if current["revision"] != expected_revision:
                raise PlatformError(
                    409, ErrorCode.CONFIG_REVISION_CONFLICT, "configuration revision changed"
                )
            row = await (
                await conn.execute(
                    """
                    INSERT INTO config_revisions
                        (service_id, revision, config, config_schema_version, source, note)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        service_id,
                        expected_revision + 1,
                        Jsonb(config),
                        manifest.config_schema_version,
                        source,
                        note,
                    ),
                )
            ).fetchone()
    return config_read(row)


async def get_run(settings: Settings, run_id: UUID) -> RunRead:
    async with await connect(settings) as conn:
        row = await (
            await conn.execute(
                """
                SELECT r.*, s.agent_type FROM runs r
                JOIN services s ON s.id = r.service_id WHERE r.id = %s
                """,
                (run_id,),
            )
        ).fetchone()
    if row is None:
        raise PlatformError(404, ErrorCode.NOT_FOUND, "run not found")
    return run_read(row)


async def create_run(
    settings: Settings, service_id: str, payload: RunCreateRequest, queue_task: Any
) -> RunRead:
    key = payload.idempotency_key or str(uuid4())
    async with await connect(settings) as conn:
        async with conn.transaction():
            service = await (
                await conn.execute(
                    """
                    SELECT s.*, a.manifest FROM services s
                    JOIN agent_types a ON a.agent_type = s.agent_type
                    WHERE s.id = %s AND s.enabled = true
                    """,
                    (service_id,),
                )
            ).fetchone()
            if service is None:
                raise PlatformError(404, ErrorCode.NOT_FOUND, "enabled service not found")
            manifest = Manifest.model_validate(service["manifest"])
            operation_schema = manifest.operation_input_schemas.get(payload.operation)
            if operation_schema is None:
                raise PlatformError(400, ErrorCode.UNSUPPORTED_OPERATION, "operation not supported")
            errors = json_schema_errors(
                payload.operation_input, operation_schema, prefix="operation_input"
            )
            if errors:
                raise PlatformError(
                    422,
                    ErrorCode.INVALID_OPERATION_INPUT,
                    "operation input is invalid",
                    details=errors,
                )
            revision_filter = "AND revision = %s" if payload.config_revision is not None else ""
            params: tuple[Any, ...] = (
                (service_id, payload.config_revision)
                if payload.config_revision is not None
                else (service_id,)
            )
            config_row = await (
                await conn.execute(
                    f"""SELECT * FROM config_revisions WHERE service_id = %s
                    {revision_filter} ORDER BY revision DESC LIMIT 1""",
                    params,
                )
            ).fetchone()
            if config_row is None:
                raise PlatformError(
                    409, ErrorCode.INVALID_CONFIGURATION, "service has no matching config"
                )
            existing = await (
                await conn.execute(
                    "SELECT r.*, s.agent_type FROM runs r JOIN services s ON s.id = r.service_id "
                    "WHERE r.service_id = %s AND r.idempotency_key = %s",
                    (service_id, key),
                )
            ).fetchone()
            if existing:
                if (
                    existing["operation"] != payload.operation
                    or existing["config_revision"] != config_row["revision"]
                    or existing["operation_input"] != payload.operation_input
                ):
                    raise PlatformError(
                        409, ErrorCode.IDEMPOTENCY_CONFLICT, "key reused for another run"
                    )
                return run_read(existing)
            row = await (
                await conn.execute(
                    """
                    INSERT INTO runs
                        (service_id, operation, state, idempotency_key, config_revision,
                         config_snapshot, operation_input, collection_window, execution_limits,
                         agent_contract_version)
                    VALUES (%s, %s, 'queued', %s, %s, %s, %s, %s, %s, %s)
                    RETURNING *
                    """,
                    (
                        service_id,
                        payload.operation,
                        key,
                        config_row["revision"],
                        Jsonb(config_row["config"]),
                        Jsonb(payload.operation_input),
                        Jsonb(payload.collection_window.model_dump(mode="json"))
                        if payload.collection_window
                        else None,
                        Jsonb(payload.execution_limits.model_dump(mode="json")),
                        manifest.contract_version,
                    ),
                )
            ).fetchone()
            await queue_task.configure(connection=conn).defer_async(run_id=str(row["id"]))
    row["agent_type"] = service["agent_type"]
    return run_read(row)


def report_checksum(report: ReportEnvelope) -> str:
    canonical = json.dumps(report.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


async def get_report(settings: Settings, report_id: UUID) -> ReportDetail:
    async with await connect(settings) as conn:
        row = await (
            await conn.execute(
                """
                SELECT p.*, s.agent_type FROM reports p
                JOIN services s ON s.id = p.service_id WHERE p.id = %s
                """,
                (report_id,),
            )
        ).fetchone()
    if row is None:
        raise PlatformError(404, ErrorCode.NOT_FOUND, "report not found")
    return ReportDetail(
        id=row["id"],
        run_id=row["run_id"],
        service_id=row["service_id"],
        agent_type=row["agent_type"],
        schema_version=row["schema_version"],
        envelope=ReportEnvelope.model_validate(row["envelope"]),
        revision=row["revision"],
        supersedes_report_id=row["supersedes_report_id"],
        published_at=row["published_at"],
        url=settings.public_base_url.rstrip("/") + f"/reports/{row['id']}",
    )


async def list_reports(
    settings: Settings, *, limit: int = 20, cursor: str | None = None, service_id: str | None = None
) -> Page[ReportSummary]:
    boundary: tuple[datetime, UUID] | None = None
    if cursor:
        try:
            decoded = base64.urlsafe_b64decode(cursor.encode("ascii")).decode("utf-8")
            timestamp, identifier = decoded.split("|", 1)
            boundary = (datetime.fromisoformat(timestamp), UUID(identifier))
        except (ValueError, UnicodeError) as exc:
            raise PlatformError(422, ErrorCode.INVALID_REQUEST, "invalid report cursor") from exc
    params: list[Any] = []
    where: list[str] = ["p.is_current = true"]
    if service_id is not None:
        where.append("p.service_id = %s")
        params.append(service_id)
    if boundary is not None:
        where.append("(p.published_at, p.id) < (%s, %s)")
        params.extend(boundary)
    params.append(limit + 1)
    query = (
        "SELECT p.*, s.agent_type FROM reports p JOIN services s ON s.id = p.service_id "
        f"WHERE {' AND '.join(where)} ORDER BY p.published_at DESC, p.id DESC LIMIT %s"
    )
    async with await connect(settings) as conn:
        rows = await (await conn.execute(query, params)).fetchall()
    has_more = len(rows) > limit
    rows = rows[:limit]
    items = [
        ReportSummary(
            id=row["id"],
            run_id=row["run_id"],
            service_id=row["service_id"],
            agent_type=row["agent_type"],
            outcome=row["outcome"],
            title=row["title"],
            recap=row["recap"],
            revision=row["revision"],
            supersedes_report_id=row["supersedes_report_id"],
            published_at=row["published_at"],
            url=settings.public_base_url.rstrip("/") + f"/reports/{row['id']}",
        )
        for row in rows
    ]
    next_cursor = None
    if has_more and rows:
        raw = f"{rows[-1]['published_at'].isoformat()}|{rows[-1]['id']}"
        next_cursor = base64.urlsafe_b64encode(raw.encode()).decode()
    return Page[ReportSummary](items=items, next_cursor=next_cursor, has_more=has_more)
