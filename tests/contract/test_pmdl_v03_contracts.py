"""Contract tests validating ISC Pydantic v2 models against PMDL v0.2.0 & v0.3.0 schemas."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from src.uservice.pipeline.models.contract.pipeline import (
    PipelineCreateRequest,
    PipelineResponse,
    PipelineRunAllocationResponse,
    PipelineRunTriggerRequest,
    PipelineUpdateRequest,
    parse_memory_bytes,
)
from src.uservice.retention.models.contract.retention import (
    CleanupAuditRecord,
    DatasetRestoreRequest,
    DatasetRetentionState,
    DatasetTTLSetRequest,
    ProjectRetentionSummary,
    ProjectTTLDefaultsRequest,
    validate_safe_identifier,
)


def test_dataset_ttl_set_request_valid_and_invalid():
    req = DatasetTTLSetRequest(
        tier="BRONZE",
        ttl_expression="30d",
        granularity="TIMESTAMP_COLUMN",
        timestamp_column="timestamp",
        grace_period_expression="24h",
    )
    assert req.ttl_expression == "30d"
    assert req.timestamp_column == "timestamp"

    # Missing timestamp_column when TIMESTAMP_COLUMN
    with pytest.raises(ValidationError):
        DatasetTTLSetRequest(tier="BRONZE", ttl_expression="30d", granularity="TIMESTAMP_COLUMN")

    # Zero / negative / malformed TTL rejected
    for bad in ("0d", "-5d", "invalid", ""):
        with pytest.raises(ValidationError):
            DatasetTTLSetRequest(ttl_expression=bad)


def test_dataset_retention_state_matches_pmdl_v02_payload():
    payload = {
        "project_id": "default-theater",
        "dataset_id": "swarm_telemetry",
        "tier": "BRONZE",
        "policy_source": "DATASET_EXPLICIT",
        "effective_ttl_expression": "30d",
        "effective_ttl_seconds": 2592000,
        "granularity": "TIMESTAMP_COLUMN",
        "timestamp_column": "timestamp",
        "grace_period_expression": "24h",
        "grace_period_seconds": 86400,
        "reference_timestamp": "2026-12-01T10:00:00Z",
        "expires_at": "2026-12-31T10:00:00Z",
        "soft_deleted_at": None,
        "purge_after": None,
        "retention_hold": False,
        "hold_reason": None,
        "lifecycle_status": "ACTIVE",
        "auto_restored": False,
    }
    state = DatasetRetentionState.model_validate(payload)
    assert state.effective_ttl_seconds == 2592000
    assert state.granularity == "TIMESTAMP_COLUMN"


def test_project_defaults_and_restore_safeguards():
    defaults = ProjectTTLDefaultsRequest(
        target_scope="QUERY_DATA",
        query_artifact_type="MATERIALIZED_EXPORT",
        ttl_expression="14d",
    )
    assert defaults.query_artifact_type == "MATERIALIZED_EXPORT"

    with pytest.raises(ValidationError):
        ProjectTTLDefaultsRequest(target_scope="TIER", ttl_expression="30d")

    with pytest.raises(ValidationError):
        DatasetRestoreRequest(tier="BRONZE", ttl_expression=None, retention_hold=False)

    restored = DatasetRestoreRequest(tier="BRONZE", ttl_expression="60d")
    assert restored.ttl_expression == "60d"


def test_project_retention_summary_and_cleanup_audit_contract():
    summary = ProjectRetentionSummary.model_validate(
        {
            "project_id": "default-theater",
            "default_policies": {"BRONZE": "30d", "SQL_RESULT_CACHE": "1h"},
            "counts": {"active": 4, "expiring_within_24h": 1, "held": 1, "soft_deleted": 0, "purged_tombstones": 2},
            "datasets": [
                {
                    "dataset_id": "swarm_telemetry",
                    "tier": "BRONZE",
                    "effective_ttl_expression": "30d",
                    "granularity": "TIMESTAMP_COLUMN",
                    "age_seconds": 1000,
                    "remaining_seconds": 2591000,
                    "expires_at": "2026-12-31T10:00:00Z",
                    "retention_hold": False,
                    "lifecycle_status": "ACTIVE",
                }
            ],
            "query_artifacts_summary": {
                "active_caches": 5,
                "materialized_exports": 2,
                "query_history_logs": 40,
                "total_size_bytes": 1048576,
            },
        }
    )
    assert summary.counts["held"] == 1

    audit = CleanupAuditRecord.model_validate(
        {
            "run_id": "d290f1ee-6c54-4b01-90e6-d701748f0851",
            "trigger_type": "DRY_RUN",
            "project_id": "default-theater",
            "initiated_by": "commander-1",
            "status": "SUCCESS",
            "datasets_evaluated": 5,
            "datasets_soft_deleted": 1,
            "datasets_purged": 1,
            "bytes_reclaimed": 52428800,
            "skipped_held_count": 1,
            "started_at": "2026-12-30T10:00:00Z",
            "completed_at": "2026-12-30T10:00:01Z",
            "duration_ms": 840,
        }
    )
    assert audit.bytes_reclaimed == 52428800


def test_pipeline_resource_contracts_and_floors():
    assert parse_memory_bytes("2g") == 2 * 1024**3
    assert parse_memory_bytes("2048m") == 2 * 1024**3
    assert parse_memory_bytes("64MB") == 64 * 1024**2

    # Below minimum floors rejected
    with pytest.raises(ValidationError):
        PipelineCreateRequest(name="p1", script_content="print(1)", default_cpu_limit=0.05)
    with pytest.raises(ValidationError):
        PipelineCreateRequest(name="p1", script_content="print(1)", default_memory_limit="32m")
    with pytest.raises(ValidationError):
        PipelineRunTriggerRequest(target_dataset="clean_logs", memory_limit="badunit")

    # Path traversal rejected
    with pytest.raises(ValueError):
        validate_safe_identifier("../escape", "project_id")

    req = PipelineUpdateRequest(default_cpu_limit=2.5, default_memory_limit="2048m")
    assert req.default_cpu_limit == 2.5

    pl = PipelineResponse.model_validate(
        {
            "pipeline_id": "pl-1",
            "project_id": "default-theater",
            "name": "cleanse_telemetry",
            "stage": "BRONZE_TO_SILVER",
            "docker_image": "artemis-pipeline-runner:latest",
            "default_cpu_limit": 1.5,
            "default_memory_limit": "1g",
        }
    )
    assert pl.default_cpu_limit == 1.5

    oom_run = PipelineRunAllocationResponse.model_validate(
        {
            "run_id": "run-oom-1",
            "project_id": "default-theater",
            "pipeline_id": "pl-1",
            "status": "FAILED",
            "stage": "BRONZE_TO_SILVER",
            "target_tier": "SILVER",
            "target_dataset": "clean_logs",
            "exit_code": 137,
            "effective_cpu_limit": 1.5,
            "effective_memory_limit": "128m",
            "resource_clamped": False,
            "oom_killed": True,
            "oom_diagnostic": "Out of Memory (OOM): Container killed (exit code 137) after exceeding effective memory limit of 128m.",
        }
    )
    assert oom_run.oom_killed is True
    assert "128m" in (oom_run.oom_diagnostic or "")
