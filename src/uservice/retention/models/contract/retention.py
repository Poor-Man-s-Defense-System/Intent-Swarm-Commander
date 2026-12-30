"""Pydantic v2 contracts for PMDL v0.2.0 Dataset & Query Data TTL Retention."""

from __future__ import annotations

from datetime import datetime
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from src.uservice.base.pmdl_client import StorageTier, validate_safe_identifier

TTLGranularity = Literal["INGESTION_AGE", "TIMESTAMP_COLUMN"]
TTLTargetScope = Literal["PROJECT", "TIER", "QUERY_DATA"]
QueryArtifactType = Literal[
    "SQL_RESULT_CACHE",
    "AI_RAG_CACHE",
    "MATERIALIZED_EXPORT",
    "QUERY_HISTORY_LOG",
]
DatasetLifecycleStatus = Literal[
    "ACTIVE",
    "EXPIRING_SOON",
    "HELD",
    "SOFT_DELETED",
    "EXPIRED",
    "PURGED",
    "CLEANUP_PENDING_RETRY",
]
CleanupTriggerType = Literal["SCHEDULED", "MANUAL", "DRY_RUN"]
CleanupRunStatus = Literal["RUNNING", "SUCCESS", "PARTIAL_FAILURE", "FAILED"]

_TTL_DURATION_RE = re.compile(r"^(?:never|[1-9]\d*(?:s|m|h|d|w|mo|y))$", re.IGNORECASE)
_GRACE_DURATION_RE = re.compile(r"^(?:0[smhd]?|[1-9]\d*(?:s|m|h|d|w))$", re.IGNORECASE)


def _validate_ttl_expression(value: str) -> str:
    cleaned = value.strip()
    if not _TTL_DURATION_RE.match(cleaned):
        raise ValueError(
            f"Invalid ttl_expression '{value}'. Expected positive duration (e.g. '24h', '30d', '1w') or 'never'."
        )
    return cleaned.lower()


def _validate_grace_expression(value: str) -> str:
    cleaned = value.strip()
    if not _GRACE_DURATION_RE.match(cleaned):
        raise ValueError(
            f"Invalid grace_period_expression '{value}'. Expected non-negative duration (e.g. '0h', '24h', '7d')."
        )
    return cleaned.lower()


class DatasetTTLSetRequest(BaseModel):
    tier: StorageTier = "BRONZE"
    ttl_expression: str
    granularity: TTLGranularity = "INGESTION_AGE"
    timestamp_column: str | None = None
    grace_period_expression: str = "24h"

    @field_validator("ttl_expression")
    @classmethod
    def check_ttl_expression(cls, v: str) -> str:
        return _validate_ttl_expression(v)

    @field_validator("grace_period_expression")
    @classmethod
    def check_grace_expression(cls, v: str) -> str:
        return _validate_grace_expression(v)

    @model_validator(mode="after")
    def check_timestamp_column_required(self) -> "DatasetTTLSetRequest":
        if self.granularity == "TIMESTAMP_COLUMN":
            if not self.timestamp_column or not self.timestamp_column.strip():
                raise ValueError("timestamp_column is required when granularity is 'TIMESTAMP_COLUMN'.")
            self.timestamp_column = validate_safe_identifier(self.timestamp_column, "timestamp_column")
        return self


class DatasetRetentionState(BaseModel):
    project_id: str
    dataset_id: str
    tier: StorageTier
    policy_source: str
    effective_ttl_expression: str
    effective_ttl_seconds: int | None = None
    granularity: TTLGranularity
    timestamp_column: str | None = None
    grace_period_expression: str = "24h"
    grace_period_seconds: int = 86400
    reference_timestamp: datetime | None = None
    expires_at: datetime | None = None
    soft_deleted_at: datetime | None = None
    purge_after: datetime | None = None
    retention_hold: bool = False
    hold_reason: str | None = None
    lifecycle_status: DatasetLifecycleStatus = "ACTIVE"
    auto_restored: bool = False


class ProjectTTLDefaultsRequest(BaseModel):
    target_scope: TTLTargetScope
    tier: StorageTier | None = None
    query_artifact_type: QueryArtifactType | None = None
    ttl_expression: str
    grace_period_expression: str = "24h"

    @field_validator("ttl_expression")
    @classmethod
    def check_ttl_expression(cls, v: str) -> str:
        return _validate_ttl_expression(v)

    @field_validator("grace_period_expression")
    @classmethod
    def check_grace_expression(cls, v: str) -> str:
        return _validate_grace_expression(v)

    @model_validator(mode="after")
    def check_scope_fields(self) -> "ProjectTTLDefaultsRequest":
        if self.target_scope == "TIER" and self.tier is None:
            raise ValueError("tier is required when target_scope is 'TIER'.")
        if self.target_scope == "QUERY_DATA" and self.query_artifact_type is None:
            raise ValueError("query_artifact_type is required when target_scope is 'QUERY_DATA'.")
        return self


class RetentionHoldRequest(BaseModel):
    tier: StorageTier = "BRONZE"
    retention_hold: bool
    reason: str | None = None


class DatasetRestoreRequest(BaseModel):
    tier: StorageTier = "BRONZE"
    ttl_expression: str | None = None
    retention_hold: bool = False
    reason: str | None = None

    @field_validator("ttl_expression")
    @classmethod
    def check_optional_ttl(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return _validate_ttl_expression(v)

    @model_validator(mode="after")
    def check_restore_safeguard(self) -> "DatasetRestoreRequest":
        if not self.ttl_expression and not self.retention_hold:
            raise ValueError(
                "Restore requires either a non-expired ttl_expression or retention_hold=true."
            )
        return self


class DatasetRetentionSummaryItem(BaseModel):
    dataset_id: str
    tier: StorageTier
    effective_ttl_expression: str
    granularity: TTLGranularity = "INGESTION_AGE"
    age_seconds: int = 0
    remaining_seconds: int | None = None
    expires_at: datetime | None = None
    retention_hold: bool = False
    lifecycle_status: DatasetLifecycleStatus = "ACTIVE"


class QueryArtifactsSummary(BaseModel):
    active_caches: int = 0
    materialized_exports: int = 0
    query_history_logs: int = 0
    total_size_bytes: int = 0


class ProjectRetentionSummary(BaseModel):
    project_id: str
    default_policies: dict[str, str] = Field(default_factory=dict)
    counts: dict[str, int] = Field(default_factory=dict)
    datasets: list[DatasetRetentionSummaryItem] = Field(default_factory=list)
    query_artifacts_summary: QueryArtifactsSummary = Field(default_factory=QueryArtifactsSummary)


class CleanupTriggerRequest(BaseModel):
    dry_run: bool = True
    include_query_artifacts: bool = True


class CleanupCandidateItem(BaseModel):
    item_type: str
    project_id: str
    dataset_id: str | None = None
    tier: str | None = None
    action: str
    bytes_reclaimed: int = 0
    reason: str = ""


class CleanupAuditRecord(BaseModel):
    run_id: str
    trigger_type: CleanupTriggerType
    project_id: str | None = None
    initiated_by: str
    status: CleanupRunStatus
    datasets_evaluated: int = 0
    datasets_soft_deleted: int = 0
    datasets_purged: int = 0
    partitions_compacted: int = 0
    rows_pruned: int = 0
    query_artifacts_purged: int = 0
    graph_elements_pruned: int = 0
    tombstones_created: int = 0
    bytes_reclaimed: int = 0
    skipped_held_count: int = 0
    skipped_locked_count: int = 0
    candidate_items: list[CleanupCandidateItem] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    started_at: datetime
    completed_at: datetime | None = None
    duration_ms: int | None = None
    details: dict[str, Any] = Field(default_factory=dict)
