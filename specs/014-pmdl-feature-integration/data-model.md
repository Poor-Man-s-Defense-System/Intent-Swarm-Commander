# Data Model: PMDL v0.3 Feature Integration & Documentation Update

**Feature**: `014-pmdl-feature-integration`  
**Date**: 2026-12-30  
**Spec**: [spec.md](spec.md)

## Overview

In the Hybrid Control/Data Plane architecture, **PMDL** (`pmdl_api` + `pmdl_postgres`) is the system of record for retention policies, dataset lifecycle states, cleanup audit runs, pipeline definitions, and pipeline execution records. **ISC** defines strongly-typed Pydantic v2 contract models in `src/uservice/retention/models/contract/` and `src/uservice/pipeline/models/contract/` that validate requests at the unified C2 boundary, enforce theater/project scoping, and hydrate responses for the Tactical Dashboard UI and AAR read-time filtering.

---

## 1. Retention & TTL Domain Models (`src/uservice/retention/models/contract/retention.py`)

### Enumerations

- `StorageTier`: `"BRONZE" | "SILVER" | "GOLD"`
- `TTLGranularity`: `"INGESTION_AGE" | "TIMESTAMP_COLUMN"`
- `TTLTargetScope`: `"PROJECT" | "TIER" | "QUERY_DATA"`
- `QueryArtifactType`: `"SQL_RESULT_CACHE" | "AI_RAG_CACHE" | "MATERIALIZED_EXPORT" | "QUERY_HISTORY_LOG"`
- `DatasetLifecycleStatus`: `"ACTIVE" | "EXPIRING_SOON" | "HELD" | "SOFT_DELETED" | "EXPIRED" | "PURGED" | "CLEANUP_PENDING_RETRY"`
- `CleanupTriggerType`: `"SCHEDULED" | "MANUAL" | "DRY_RUN"`
- `CleanupRunStatus`: `"RUNNING" | "SUCCESS" | "PARTIAL_FAILURE" | "FAILED"`

### Entities & Contracts

#### `DatasetTTLSetRequest`
- `tier: StorageTier = "BRONZE"`
- `ttl_expression: str` (non-empty duration such as `"30d"`, `"24h"`, `"7d"`, `"never"`)
- `granularity: TTLGranularity = "INGESTION_AGE"`
- `timestamp_column: str | None = None` (**Validation**: required and non-empty when `granularity == "TIMESTAMP_COLUMN"`)
- `grace_period_expression: str = "24h"` (`"0h"` allowed for immediate purge)

#### `DatasetRetentionState` (maps to spec `MissionDatasetLifecycle`)
- `project_id: str`
- `dataset_id: str`
- `tier: StorageTier`
- `policy_source: str` (`"DATASET_EXPLICIT" | "TIER_DEFAULT" | "PROJECT_DEFAULT" | "SYSTEM_DEFAULT"`)
- `effective_ttl_expression: str`
- `effective_ttl_seconds: int | None` (`None` when `"never"`)
- `granularity: TTLGranularity`
- `timestamp_column: str | None`
- `grace_period_expression: str`
- `grace_period_seconds: int`
- `reference_timestamp: datetime | None`
- `expires_at: datetime | None`
- `soft_deleted_at: datetime | None`
- `purge_after: datetime | None`
- `retention_hold: bool`
- `hold_reason: str | None`
- `lifecycle_status: DatasetLifecycleStatus`
- `auto_restored: bool = False`

#### `ProjectTTLDefaultsRequest` (maps to spec `RetentionPolicy`)
- `target_scope: TTLTargetScope`
- `tier: StorageTier | None = None` (**Validation**: required when `target_scope == "TIER"`)
- `query_artifact_type: QueryArtifactType | None = None` (**Validation**: required when `target_scope == "QUERY_DATA"`)
- `ttl_expression: str`
- `grace_period_expression: str = "24h"`

#### `RetentionHoldRequest`
- `tier: StorageTier = "BRONZE"`
- `retention_hold: bool`
- `reason: str | None = None` (**Validation**: non-empty reason recommended/required when `retention_hold == True`)

#### `DatasetRestoreRequest`
- `tier: StorageTier = "BRONZE"`
- `ttl_expression: str | None = None`
- `retention_hold: bool = False`
- `reason: str | None = None`
- **Validation**: At least one of `ttl_expression` (non-empty) or `retention_hold=True` MUST be provided (`FR-006`).

#### `ProjectRetentionSummary` (maps to spec `MissionDatasetLifecycle` + `QueryArtifactLifecycle`)
- `project_id: str`
- `default_policies: dict[str, str]`
- `counts: dict[str, int]` (`active`, `expiring_within_24h`, `held`, `soft_deleted`, `purged_tombstones`)
- `datasets: list[DatasetRetentionSummaryItem]`
- `query_artifacts_summary: QueryArtifactsSummary` (`active_caches`, `materialized_exports`, `query_history_logs`, `total_size_bytes`)

#### `CleanupTriggerRequest`
- `dry_run: bool = True`
- `include_query_artifacts: bool = True`

#### `CleanupAuditRecord` (maps to PMDL `CleanupJobRunContract`)
- `run_id: str`
- `trigger_type: CleanupTriggerType`
- `project_id: str | None`
- `initiated_by: str`
- `status: CleanupRunStatus`
- `datasets_evaluated: int`
- `datasets_soft_deleted: int`
- `datasets_purged: int`
- `partitions_compacted: int`
- `rows_pruned: int`
- `query_artifacts_purged: int`
- `graph_elements_pruned: int`
- `tombstones_created: int`
- `bytes_reclaimed: int`
- `skipped_held_count: int`
- `skipped_locked_count: int`
- `candidate_items: list[CleanupCandidateItem]`
- `errors: list[str]`
- `started_at: datetime`
- `completed_at: datetime | None`
- `duration_ms: int | None`

### Dataset Lifecycle State Transitions

```text
ACTIVE ──(within 24h of expires_at)──> EXPIRING_SOON
ACTIVE / EXPIRING_SOON ──(hold=true)──> HELD
HELD ──(hold=false)──> ACTIVE | EXPIRING_SOON
ACTIVE / EXPIRING_SOON ──(now >= expires_at, cleanup tick)──> SOFT_DELETED
SOFT_DELETED ──(explicit restore OR TTL extended OR hold=true within grace_period)──> ACTIVE | HELD
SOFT_DELETED ──(now >= purge_after, cleanup tick)──> PURGED (with LineageTombstone) | CLEANUP_PENDING_RETRY
CLEANUP_PENDING_RETRY ──(subsequent idempotent cleanup retry succeeds)──> PURGED
```

---

## 2. Pipeline Resource Limits Domain Models (`src/uservice/pipeline/models/contract/pipeline.py`)

### Enumerations

- `PipelineStage`: `"BRONZE_TO_SILVER" | "SILVER_TO_GOLD" | "CUSTOM"`
- `PipelineRunStatus`: `"PENDING" | "RUNNING" | "SUCCESS" | "FAILED"`
- `ResourceResolutionSource`: `"run_override" | "pipeline_default" | "system_default"`
- `ResourceOverflowPolicy`: `"reject" | "clamp"`

### Entities & Contracts

#### `PipelineCreateRequest` / `PipelineUpdateRequest` (maps to spec `PipelineResourceProfile`)
- `name: str` (required on create)
- `description: str | None = None`
- `stage: PipelineStage` (required on create)
- `script_content: str` (required on create)
- `docker_image: str = "artemis-pipeline-runner:latest"`
- `default_cpu_limit: float | None = None` (**Validation**: if set, `>= 0.1`)
- `default_memory_limit: str | None = None` (**Validation**: if set, matches `^\d+(b|k|kb|m|mb|g|gb)$` case-insensitive and `>= 64m`)

#### `PipelineResponse`
- `pipeline_id: str`
- `project_id: str`
- `name: str`
- `description: str | None`
- `stage: str`
- `docker_image: str`
- `default_cpu_limit: float | None`
- `default_memory_limit: str | None`
- `version: int`
- `created_by: str`
- `created_at: datetime`
- `updated_at: datetime`

#### `PipelineRunTriggerRequest`
- `input_datasets: list[str]`
- `target_dataset: str`
- `target_tier: StorageTier = "SILVER"`
- `timeout_seconds: int = 300` (`ge=10, le=3600`)
- `cpu_limit: float | None = None` (**Validation**: if set, `>= 0.1`)
- `memory_limit: str | None = None` (**Validation**: if set, valid size string `>= 64m`)

#### `PipelineRunAllocationResponse` (maps to spec `PipelineRunAllocation`)
- `run_id: str`
- `project_id: str`
- `pipeline_id: str`
- `status: PipelineRunStatus`
- `stage: str`
- `target_tier: StorageTier`
- `target_dataset: str`
- `records_processed: int`
- `duration_ms: int | None`
- `exit_code: int | None`
- `logs: str`
- `effective_cpu_limit: float`
- `effective_memory_limit: str`
- `requested_cpu_limit: float | None`
- `requested_memory_limit: str | None`
- `resource_clamped: bool`
- `oom_killed: bool` (derived from `details.oom_killed` or `exit_code == 137`)
- `oom_diagnostic: str | None` (populated from `details.error` / `logs` when `oom_killed == True`)
- `cpu_source: ResourceResolutionSource | None`
- `memory_source: ResourceResolutionSource | None`
- `details: dict[str, Any]`
- `started_at: datetime`
- `completed_at: datetime | None`

---

## 3. AAR Read-Time TTL Enforcement Model

- **Swarm Telemetry Dataset Binding**: Every theater `project_id` binds its archived flight telemetry to dataset ID `swarm_telemetry` in tier `BRONZE`, auto-initialized with `granularity="TIMESTAMP_COLUMN"`, `timestamp_column="timestamp"`, `ttl_expression="30d"`, `grace_period_expression="24h"`.
- **AAR Query Cut-Off Resolution**:
  - `AnalyticsFacade.run_aar(project_id, from_ts, ...)` calls `RetentionFacade.get_dataset_ttl(project_id, "swarm_telemetry", tier="BRONZE")`.
  - If PMDL is unreachable → raises `PmdlUnavailableError` (HTTP `503`).
  - If `lifecycle_status in {"SOFT_DELETED", "EXPIRED", "PURGED"}` → returns empty `AarQueryResponse` immediately (zero expired rows surfaced).
  - If `granularity == "TIMESTAMP_COLUMN"` and `effective_ttl_seconds is not None` → computes `ttl_cutoff = now_utc - timedelta(seconds=effective_ttl_seconds)` and enforces `effective_from_ts = max(from_ts, ttl_cutoff)` before invoking `DuckdbAarRunner`.
