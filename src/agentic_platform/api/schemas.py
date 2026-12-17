from __future__ import annotations

from enum import StrEnum
from typing import Any, TypeVar
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from agentic_sdk.contracts import (
    AgentModel,
    CollectionWindow,
    ErrorBody,
    ExecutionLimits,
    ReportEnvelope,
    RunState,
)
from croniter import croniter
from pydantic import AwareDatetime, Field, field_validator, model_validator

T = TypeVar("T")


class Page[T](AgentModel):
    items: list[T]
    next_cursor: str | None = None
    has_more: bool = False


class AuthenticatedUser(AgentModel):
    id: str
    subject: str
    display_name: str


class ServiceSummary(AgentModel):
    id: str = Field(
        description="Configured service instance ID, for example research-radar-theory."
    )
    agent_type: str = Field(
        description="Agent implementation type from the manifest, for example research-radar."
    )
    display_name: str
    implementation_version: str
    contract_version: str
    status: str
    config_revision: int | None = None
    registered_at: AwareDatetime
    last_seen_at: AwareDatetime | None = None


class ServiceCreateRequest(AgentModel):
    id: str = Field(pattern=r"^[a-z][a-z0-9-]{1,62}$")
    agent_type: str = Field(pattern=r"^[a-z][a-z0-9-]{1,62}$")
    display_name: str = Field(min_length=1, max_length=120)


class ConfigSource(StrEnum):
    API = "api"
    DASHBOARD = "dashboard"
    YAML_IMPORT = "yaml_import"
    BOOTSTRAP = "bootstrap"


class ConfigRevisionResponse(AgentModel):
    service_id: str
    revision: int
    config: dict[str, Any]
    source: ConfigSource
    note: str | None = None
    created_at: AwareDatetime


class ConfigUpdateRequest(AgentModel):
    expected_revision: int = Field(
        ge=0,
        description=(
            "Revision the caller last read. 0 means no revision exists yet. "
            "A mismatch returns 409 config_revision_conflict."
        ),
    )
    config: dict[str, Any]
    source: ConfigSource = ConfigSource.API
    note: str | None = Field(default=None, max_length=500)


class RunCreateRequest(AgentModel):
    operation: str = Field(pattern=r"^[a-z][a-z0-9_.-]{0,63}$")
    config_revision: int | None = Field(
        default=None,
        ge=1,
        description=(
            "Pinned configuration revision; omit to use the latest revision at dispatch time."
        ),
    )
    operation_input: dict[str, Any] = Field(default_factory=dict)
    collection_window: CollectionWindow | None = None
    execution_limits: ExecutionLimits = Field(default_factory=ExecutionLimits)
    idempotency_key: str | None = Field(
        default=None,
        min_length=8,
        max_length=200,
        description="Optional caller key. The platform generates one when omitted.",
    )


class RunRead(AgentModel):
    id: UUID
    service_id: str = Field(description="Configured service instance ID.")
    agent_type: str
    operation: str
    state: RunState
    cancel_requested: bool = False
    config_revision: int
    agent_run_id: str | None = None
    result_available: bool = False
    error: ErrorBody | None = None
    created_at: AwareDatetime
    updated_at: AwareDatetime
    started_at: AwareDatetime | None = None
    finished_at: AwareDatetime | None = None


class ScheduleMisfirePolicy(StrEnum):
    COALESCE = "coalesce"
    SKIP = "skip"


class ScheduleOverlapPolicy(StrEnum):
    SKIP = "skip"
    QUEUE = "queue"


class NotificationTrigger(StrEnum):
    NEW_RESULTS = "new_results"
    PARTIAL_RESULTS = "partial_results"
    NO_NEW_RESULTS = "no_new_results"
    FINAL_FAILURE = "final_failure"


class ScheduleBase(AgentModel):
    service_id: str = Field(
        pattern=r"^[a-z][a-z0-9-]{1,62}$",
        description=(
            "Configured service instance ID, for example research-radar-theory. "
            "The same agent type can have multiple instances with different schedules."
        ),
    )
    operation: str = Field(pattern=r"^[a-z][a-z0-9_.-]{0,63}$")
    cron: str = Field(min_length=1, max_length=100)
    timezone: str = Field(min_length=1, max_length=64)
    enabled: bool = True
    misfire_policy: ScheduleMisfirePolicy = ScheduleMisfirePolicy.COALESCE
    overlap_policy: ScheduleOverlapPolicy = ScheduleOverlapPolicy.SKIP
    max_concurrent_runs: int = Field(default=1, ge=1, le=10)
    timeout_seconds: int = Field(default=1800, ge=1, le=86_400)
    max_attempts: int = Field(default=3, ge=1, le=10)
    notify_on: list[NotificationTrigger] = Field(
        default_factory=lambda: [
            NotificationTrigger.NEW_RESULTS,
            NotificationTrigger.PARTIAL_RESULTS,
            NotificationTrigger.FINAL_FAILURE,
        ]
    )

    @field_validator("cron")
    @classmethod
    def _validate_cron(cls, value: str) -> str:
        if not croniter.is_valid(value):
            raise ValueError("invalid cron expression")
        return value

    @field_validator("timezone")
    @classmethod
    def _validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError as exc:
            raise ValueError("must be a valid IANA timezone name") from exc
        return value

    @model_validator(mode="after")
    def _unique_notifications(self) -> ScheduleBase:
        if len(set(self.notify_on)) != len(self.notify_on):
            raise ValueError("notify_on must not contain duplicates")
        return self


class ScheduleCreateRequest(ScheduleBase):
    pass


class ScheduleUpdateRequest(ScheduleBase):
    expected_version: int = Field(ge=1)


class ScheduleRead(ScheduleBase):
    id: UUID
    version: int = Field(ge=1)
    created_at: AwareDatetime
    updated_at: AwareDatetime
    paused_at: AwareDatetime | None = None


class ReportSummary(AgentModel):
    id: UUID
    run_id: UUID
    service_id: str = Field(description="Configured service instance ID.")
    agent_type: str
    outcome: str
    title: str
    recap: str
    revision: int = Field(ge=1)
    supersedes_report_id: UUID | None = None
    published_at: AwareDatetime
    url: str


class ReportDetail(AgentModel):
    id: UUID
    run_id: UUID
    service_id: str = Field(description="Configured service instance ID.")
    agent_type: str
    schema_version: str
    envelope: ReportEnvelope
    revision: int = Field(ge=1)
    supersedes_report_id: UUID | None = None
    published_at: AwareDatetime
    url: str


class FeedbackState(StrEnum):
    NEUTRAL = "neutral"
    SAVED = "saved"
    DISMISSED = "dismissed"
    RELEVANT = "relevant"
    NOT_RELEVANT = "not_relevant"


class ItemFeedbackRequest(AgentModel):
    state: FeedbackState
    note: str | None = Field(default=None, max_length=500)


class ItemFeedbackResponse(AgentModel):
    item_id: str
    user_id: str
    state: FeedbackState
    note: str | None = None
    updated_at: AwareDatetime


class HealthResponse(AgentModel):
    status: str
