# ISC Unified C2 REST API Contracts: PMDL Retention & Pipeline Governance

**Feature**: `014-pmdl-feature-integration`  
**Base URL**: `/api/v1`  
**Authentication**: OAuth 2.1 Bearer JWT validated by `auth_gateway_middleware` + scope check via `require_scopes` + theater isolation via `DomainFacade.assert_project_access(project_id)`.  
**Proxy Bypass**: `/api/v1/retention` and `/api/v1/pipelines` are registered in `_DIRECT_PREFIXES` (`src/uservice/security/proxy.py`).  
**Response Envelope**: Standard ISC `ApiResponse[T]` (`{"data": ..., "meta": ...}`).  
**Error Semantics (Fail-Fast)**:
- `400 Bad Request` / `422 Unprocessable Entity`: Invalid TTL syntax, below-floor CPU (`< 0.1`) or memory (`< 64m`), or over-cap resource request under `reject` policy.
- `403 Forbidden`: Missing required OAuth scope (`retention:read`, `retention:write`, `pipeline:read`, `pipeline:write`) or unauthorized theater (`project_id`).
- `409 Conflict`: Attempting to restore an already-`PURGED` dataset or restoring without a TTL extension / retention hold.
- `503 Service Unavailable`: `PmdlUnavailableError` — PMDL control-plane service is unreachable or returned 5xx (strict fail-fast; zero fallback).

---

## A. Retention & TTL Endpoints (`/api/v1/retention`)

### 1. Theater Retention Summary
- **Endpoint**: `GET /api/v1/retention/projects/{project_id}/summary`
- **Scope**: `retention:read`
- **Upstream PMDL**: `GET /api/v1/projects/{project_id}/ttl/summary`
- **Response `200 OK`**: `ApiResponse[ProjectRetentionSummary]`

### 2. Inspect Dataset TTL & Lifecycle Status
- **Endpoint**: `GET /api/v1/retention/projects/{project_id}/datasets/{dataset_id}/ttl?tier=BRONZE`
- **Scope**: `retention:read`
- **Upstream PMDL**: `GET /api/v1/projects/{project_id}/datasets/{dataset_id}/ttl?tier={tier}`
- **Response `200 OK`**: `ApiResponse[DatasetRetentionState]`

### 3. Set or Update Dataset TTL Policy
- **Endpoint**: `PUT /api/v1/retention/projects/{project_id}/datasets/{dataset_id}/ttl`
- **Scope**: `retention:write`
- **Request Body**: `DatasetTTLSetRequest`
- **Upstream PMDL**: `PUT /api/v1/projects/{project_id}/datasets/{dataset_id}/ttl`
- **Response `200 OK`**: `ApiResponse[DatasetRetentionState]` (includes `auto_restored: true` when extending TTL implicitly restores a `SOFT_DELETED` dataset)

### 4. Clear Dataset TTL Override
- **Endpoint**: `DELETE /api/v1/retention/projects/{project_id}/datasets/{dataset_id}/ttl?tier=BRONZE`
- **Scope**: `retention:write`
- **Upstream PMDL**: `DELETE /api/v1/projects/{project_id}/datasets/{dataset_id}/ttl?tier={tier}`
- **Response `200 OK`**: `ApiResponse[DatasetRetentionState]`

### 5. Configure Theater, Tier, or Query-Data Default TTL
- **Endpoint**: `PUT /api/v1/retention/projects/{project_id}/defaults`
- **Scope**: `retention:write`
- **Request Body**: `ProjectTTLDefaultsRequest`
- **Upstream PMDL**: `PUT /api/v1/projects/{project_id}/ttl/defaults`
- **Response `200 OK`**: `ApiResponse[dict]`

### 6. Toggle Dataset or Theater Retention Hold
- **Dataset Endpoint**: `PUT /api/v1/retention/projects/{project_id}/datasets/{dataset_id}/hold`
- **Theater Endpoint**: `PUT /api/v1/retention/projects/{project_id}/hold`
- **Scope**: `retention:write`
- **Request Body**: `RetentionHoldRequest`
- **Upstream PMDL**: `PUT /api/v1/projects/{project_id}/datasets/{dataset_id}/hold` / `PUT /api/v1/projects/{project_id}/ttl/hold`
- **Response `200 OK`**: `ApiResponse[DatasetRetentionState]`

### 7. Restore Soft-Deleted Dataset
- **Endpoint**: `POST /api/v1/retention/projects/{project_id}/datasets/{dataset_id}/restore`
- **Scope**: `retention:write`
- **Request Body**: `DatasetRestoreRequest`
- **Upstream PMDL**: `POST /api/v1/projects/{project_id}/datasets/{dataset_id}/ttl/restore`
- **Response `200 OK`**: `ApiResponse[DatasetRetentionState]`

### 8. Trigger Cleanup or Dry-Run Preview
- **Endpoint**: `POST /api/v1/retention/projects/{project_id}/cleanup`
- **Scope**: `retention:read` when `dry_run: true`; `retention:write` when `dry_run: false`
- **Request Body**: `CleanupTriggerRequest`
- **Upstream PMDL**: `POST /api/v1/projects/{project_id}/ttl/cleanup`
- **Response `200 OK`**: `ApiResponse[CleanupAuditRecord]`

### 9. List Cleanup Audit History
- **Endpoint**: `GET /api/v1/retention/projects/{project_id}/cleanup/runs?limit=20`
- **Scope**: `retention:read`
- **Upstream PMDL**: `GET /api/v1/projects/{project_id}/ttl/cleanup/runs?limit={limit}`
- **Response `200 OK`**: `ApiResponse[list[CleanupAuditRecord]]`

---

## B. Pipeline Resource Governance Endpoints (`/api/v1/pipelines`)

### 1. List Project Pipelines
- **Endpoint**: `GET /api/v1/pipelines/projects/{project_id}`
- **Scope**: `pipeline:read`
- **Upstream PMDL**: `GET /api/v1/projects/{project_id}/pipelines`
- **Response `200 OK`**: `ApiResponse[list[PipelineResponse]]`

### 2. Create Pipeline (with Optional Default CPU/Memory Limits)
- **Endpoint**: `POST /api/v1/pipelines/projects/{project_id}`
- **Scope**: `pipeline:write`
- **Request Body**: `PipelineCreateRequest`
- **Upstream PMDL**: `POST /api/v1/projects/{project_id}/pipelines`
- **Response `201 Created`**: `ApiResponse[PipelineResponse]`

### 3. Update Pipeline (including Default CPU/Memory Limits)
- **Endpoint**: `PUT /api/v1/pipelines/projects/{project_id}/{pipeline_id}`
- **Scope**: `pipeline:write`
- **Request Body**: `PipelineUpdateRequest`
- **Upstream PMDL**: `PUT /api/v1/projects/{project_id}/pipelines/{pipeline_id}`
- **Response `200 OK`**: `ApiResponse[PipelineResponse]`

### 4. Trigger Pipeline Run (with Optional Per-Run CPU/Memory Overrides)
- **Endpoint**: `POST /api/v1/pipelines/projects/{project_id}/{pipeline_id}/run`
- **Scope**: `pipeline:write`
- **Request Body**: `PipelineRunTriggerRequest`
- **Upstream PMDL**: `POST /api/v1/projects/{project_id}/pipelines/{pipeline_id}/run`
- **Response `200 OK`**: `ApiResponse[PipelineRunAllocationResponse]`
  - Includes `effective_cpu_limit`, `effective_memory_limit`, `requested_cpu_limit`, `requested_memory_limit`, `resource_clamped`, `oom_killed`, and `oom_diagnostic`.

### 5. List Pipeline Run History
- **Endpoint**: `GET /api/v1/pipelines/projects/{project_id}/{pipeline_id}/runs`
- **Scope**: `pipeline:read`
- **Upstream PMDL**: `GET /api/v1/projects/{project_id}/pipelines/{pipeline_id}/runs`
- **Response `200 OK`**: `ApiResponse[list[PipelineRunAllocationResponse]]`

---

## C. Extended Existing Analytics Contract (`/api/v1/analytics/aar`)

- `GET /api/v1/analytics/aar` and `POST /api/v1/analytics/aar` remain backwards-compatible in request/response shape, with two behavioral guarantees added:
  1. **Transparent Read-Time TTL Enforcement**: Queries automatically exclude `SOFT_DELETED`/`PURGED` telemetry datasets and clamp `from_ts` to `now - effective_ttl_seconds` for `TIMESTAMP_COLUMN` datasets, exposing `ttl_enforced: true` and `ttl_cutoff_ts` in `meta`.
  2. **Strict Fail-Fast**: If PMDL's control-plane service is unreachable during retention lookup, the endpoint returns HTTP `503 Service Unavailable` (`{"error": "pmdl_unavailable", "detail": "..."}`).
