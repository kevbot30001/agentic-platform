from __future__ import annotations

from datetime import UTC, timedelta
from uuid import uuid4

import pytest
from agentic_sdk.contracts import (
    AnalysisLevel,
    CoverageInfo,
    Evidence,
    ReportEnvelope,
    ReportItem,
    ReportOutcome,
    ReportSection,
    SourceFailure,
    utcnow,
)
from pydantic import ValidationError

from agentic_platform.api.schemas import (
    ConfigUpdateRequest,
    RunCreateRequest,
    ScheduleCreateRequest,
    ScheduleUpdateRequest,
)
from agentic_platform.web.routes import templates


def test_schedule_contract_accepts_documented_example():
    schedule = ScheduleCreateRequest.model_validate(
        {
            "service_id": "research-radar",
            "operation": "collect_and_report",
            "cron": "0 8 * * *",
            "timezone": "Europe/Paris",
            "enabled": True,
            "misfire_policy": "coalesce",
            "overlap_policy": "skip",
            "max_concurrent_runs": 1,
            "timeout_seconds": 1800,
            "max_attempts": 3,
            "notify_on": ["new_results", "partial_results", "final_failure"],
        }
    )
    assert schedule.timezone == "Europe/Paris"
    assert schedule.misfire_policy.value == "coalesce"


def test_two_instances_of_same_agent_type_can_have_distinct_schedules():
    base = {
        "operation": "collect_and_report",
        "timezone": "Europe/Paris",
    }
    theory = ScheduleCreateRequest.model_validate(
        {
            **base,
            "service_id": "research-radar-theory",
            "cron": "0 8 * * 1",
        }
    )
    general = ScheduleCreateRequest.model_validate(
        {
            **base,
            "service_id": "research-radar-general",
            "cron": "0 8 * * *",
        }
    )
    assert theory.service_id != general.service_id
    assert theory.cron != general.cron


def test_schedule_contract_rejects_bad_cron_timezone_and_duplicates():
    base = {
        "service_id": "research-radar",
        "operation": "collect_and_report",
        "cron": "not a cron",
        "timezone": "Europe/Paris",
    }
    with pytest.raises(ValidationError):
        ScheduleCreateRequest.model_validate(base)

    with pytest.raises(ValidationError):
        ScheduleCreateRequest.model_validate(
            {**base, "cron": "0 8 * * *", "timezone": "Mars/Olympus"}
        )

    with pytest.raises(ValidationError):
        ScheduleCreateRequest.model_validate(
            {
                **base,
                "cron": "0 8 * * *",
                "notify_on": ["new_results", "new_results"],
            }
        )

    with pytest.raises(ValidationError):
        ScheduleUpdateRequest.model_validate({**base, "cron": "0 8 * * *", "expected_version": 0})


def test_service_summary_distinguishes_instance_from_agent_type():
    from datetime import datetime

    from agentic_platform.api.schemas import ServiceSummary

    summary = ServiceSummary.model_validate(
        {
            "id": "research-radar-theory",
            "agent_type": "research-radar",
            "display_name": "Research Radar — my domain",
            "implementation_version": "0.1.0",
            "contract_version": "1.0",
            "status": "healthy",
            "registered_at": datetime.now(UTC).isoformat(),
        }
    )
    assert summary.id == "research-radar-theory"
    assert summary.agent_type == "research-radar"


def test_config_and_run_requests_validate_versions_and_limits():
    with pytest.raises(ValidationError):
        ConfigUpdateRequest.model_validate({"expected_revision": -1, "config": {}})

    run = RunCreateRequest.model_validate(
        {
            "operation": "collect_and_report",
            "operation_input": {},
            "execution_limits": {"timeout_seconds": 60, "max_attempts": 2},
        }
    )
    assert run.execution_limits.max_attempts == 2

    with pytest.raises(ValidationError):
        RunCreateRequest.model_validate(
            {"operation": "collect_and_report", "idempotency_key": "short"}
        )


def make_sample_report() -> ReportEnvelope:
    now = utcnow()
    return ReportEnvelope(
        run_id="agent-run-1",
        title="Research Radar — example report",
        outcome=ReportOutcome.PARTIAL,
        recap="Two new papers, with one source unavailable.",
        highlights=["New paper on example topic"],
        coverage=CoverageInfo(
            sources_checked=["arxiv", "example-feed"],
            sources_failed=[
                SourceFailure(source_id="example-feed", error="timed out", retryable=True)
            ],
            items_examined=2,
        ),
        sections=[
            ReportSection(
                id="papers",
                title="Selected papers",
                markdown="A **paper** section rendered as text, not agent HTML.",
                item_ids=["research-radar:arxiv:1234"],
            )
        ],
        items=[
            ReportItem(
                id="research-radar:arxiv:1234",
                type="paper",
                title="<script>alert('x')</script> Example paper",
                source_url="https://arxiv.org/abs/1234.5678",
                relevance="Matches the configured example research field.",
                evidence=[
                    Evidence(
                        kind="abstract",
                        text="We study an example problem.",
                        source_url="https://arxiv.org/abs/1234.5678",
                    )
                ],
                analysis_level=AnalysisLevel.ABSTRACT_ONLY,
                service_fields={"arxiv_id": "1234.5678"},
            )
        ],
        warnings=["The example feed could not be reached."],
        generated_at=now,
        collection_window={
            "start": now - timedelta(days=1),
            "end": now,
        },
    )


def test_report_template_renders_mobile_cards_and_escapes_untrusted_html():
    report = make_sample_report()
    html = templates.env.get_template("report.html").render(
        report=report,
        report_id=str(uuid4()),
        published_at=report.generated_at,
        revision=1,
        csrf_token="csrf-example",
        settings=None,
        user=None,
    )
    assert "Read full" not in html  # that button belongs to Telegram, not the report page
    assert report.recap in html
    assert "Coverage warnings" in html
    assert "example-feed: timed out" in html
    assert "abstract_only" in html
    assert "https://arxiv.org/abs/1234.5678" in html
    assert 'name="state" value="saved"' not in html  # feedback is not implemented yet
    assert 'name="csrf_token"' not in html
    assert "&lt;script&gt;alert(&#39;x&#39;)&lt;/script&gt;" in html
    assert "<script>alert('x')</script>" not in html
