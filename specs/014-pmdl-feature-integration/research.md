# Phase 0 Research: PMDL v0.3 Feature Integration & Documentation Update

**Feature**: `014-pmdl-feature-integration`  
**Date**: 2026-12-30  
**Spec**: [spec.md](spec.md)

## 1. PMDL Control-Plane Integration Architecture

- **Decision**: Add PMDL's control-plane service (`pmdl_api`, built/sourced from `Poor-Man-s-Artemis.IA` v0.3.0) to `docker-compose.yml` on `c2-shared-net` (internal port `8000`, host port `8001`, backed by dedicated `pmdl_postgres` on host port `5433` and `pmdl_redis` on `6379` while sharing `pmdl_minio`, `pmdl_memgraph`, `pmdl_mosquitto`, and `isc_temporal`). Introduce a dedicated, single-path async HTTP client (`PmdlControlPlaneClient` using `httpx.AsyncClient`) inside ISC's backend and expose two new `uservice-template` domains:
  - `src/uservice/retention/` (`api/routes.py`, `facade/retention.py`, `models/contract/retention.py`, `operations/pmdl_client.py`)
  - `src/uservice/pipeline/` (`api/routes.py`, `facade/pipeline.py`, `models/contract/pipeline.py`, `operations/pmdl_client.py`)
  Plus a shared `src/uservice/pmdl/client.py` (or `src/uservice/base/pmdl_client.py`) for authenticated HTTP calls (`PMDL_API_URL`, `PMDL_API_TOKEN` / forwarded service credentials) and typed `PmdlUnavailableError` / `PmdlValidationError` / `PmdlConflictError` exceptions.
- **Rationale**: Reuses PMDL's tested 11,000+ LOC retention engine (`policy_resolver`, `parquet_compactor`, `cleanup_engine`, `query_interceptor`) and pipeline resource validator/runner (`resource_validator`, `docker_runner`) without duplicating complex logic, while preserving ISC's existing low-latency direct data plane (MQTT telemetry, MinIO snapshots, Memgraph threat gating) and unified C2 facade (`swarm_proxy_middleware` direct prefixes).
- **Alternatives considered**:
  - *Native ISC re-implementation*: Rejected because it duplicates PMDL's entire retention, Parquet compaction, Memgraph reference-counting, and Docker cgroup enforcement codebase and creates permanent drift.
  - *Direct Dashboard-to-PMDL calls*: Rejected because it violates ISC's unified C2 facade security boundary, leaks PMDL credentials to browsers, and breaks centralized JWT/theater RBAC auditing.

## 2. Fail-Fast Semantics & TTL-Enforced AAR / SMEAC Queries

- **Decision**:
  - Define `PmdlUnavailableError` (mapped to HTTP `503 Service Unavailable` in `src/uservice/main.py` exception handlers) raised immediately whenever `PmdlControlPlaneClient` encounters a connection error, timeout, or 5xx response from PMDL.
  - Before executing AAR analytical queries (`AnalyticsFacade.run_aar`) and AI-assisted SMEAC planning queries (`SmeacCopilot`), ISC queries PMDL's retention state (`GET /api/v1/projects/{project_id}/ttl/summary` or dataset TTL endpoint) to obtain the active expiration cutoff (`expires_at`, `lifecycle_status`, `granularity`, `timestamp_column`) for the theater's `swarm_telemetry` dataset and enforces read-time filtering:
    - If `lifecycle_status` is `SOFT_DELETED` or `PURGED` (or `EXPIRED`), return empty dataset results immediately without reading expired Parquet partitions.
    - If `granularity == "TIMESTAMP_COLUMN"` with an active `effective_ttl_seconds`, clamp the effective query `from_ts` floor to `max(requested_from_ts, now_utc - effective_ttl_seconds)` so expired telemetry rows are never returned even before background Parquet compaction runs.
    - If PMDL is unreachable, raise `PmdlUnavailableError` immediately (HTTP `503`) — zero silent fallbacks, zero unverified/stale data (Constitution Principle VII & Q4 clarification).
- **Rationale**: Satisfies `FR-004`, `FR-013`, `SC-002`, and Constitution Principle VII cleanly without routing high-throughput DuckDB AAR replay frames over HTTP JSON serialization.
- **Alternatives considered**:
  - *Best-effort local AAR read with warning banner*: Rejected per user clarification (Q4: Option A) and Constitution Principle VII (no secondary fallback branches).
  - *Routing all DuckDB AAR replay queries through PMDL `/api/v1/projects/{id}/query`*: Rejected as the sole path because ISC's AAR replay relies on specialized ISC-specific window/bucket/corridor/signing schemas (`AarQueryResponse`); combining PMDL retention policy enforcement with ISC's DuckDB runner keeps AAR replay < 2s while enforcing 100% read-time TTL accuracy.

## 3. Auto-Configured Event-Timestamp Granularity for Swarm Telemetry

- **Decision**: On ISC backend startup / theater initialization (and idempotently on first telemetry archival for a `project_id`), call PMDL `PUT /api/v1/projects/{project_id}/datasets/swarm_telemetry/ttl` (if no explicit override exists yet) with:
  - `tier: "BRONZE"`
  - `ttl_expression: "30d"` (configurable via `ISC_TELEMETRY_DEFAULT_TTL`, default `"30d"`)
  - `granularity: "TIMESTAMP_COLUMN"`
  - `timestamp_column: "timestamp"`
  - `grace_period_expression: "24h"`
  Non-time-series datasets (e.g., `tactical_snapshots`, `mission_artifacts`) inherit PMDL's whole-dataset `INGESTION_AGE` tier defaults (`BRONZE: 30d`, `SILVER: 90d`, `GOLD: 365d`).
- **Rationale**: Directly implements Q3 (Option A) and `FR-002`. Swarm telemetry is append-only time-series data with a `timestamp` column in ISC's Parquet schema (`src/uservice/telemetry/operations/compactor.py`), so event-timestamp pruning expires old telemetry cleanly without wiping newly appended flights.
- **Alternatives considered**:
  - *Ingestion-age default for all datasets*: Rejected per Q3 clarification; would retain old flight rows inside mixed partitions or drop recent rows on rewrite.

## 4. Security, RBAC Scopes & Proxy Routing

- **Decision**:
  - Add `/api/v1/retention` and `/api/v1/pipelines` to `_DIRECT_PREFIXES` in `src/uservice/security/proxy.py` so requests are handled directly by ISC's central FastAPI routers rather than proxied to edge swarm containers.
  - Enforce ISC JWT scopes via `require_scopes` and `DomainFacade.assert_project_access(project_id)`:
    - Read / dry-run endpoints: `retention:read` (or `analytics:read` for AAR) and `pipeline:read`.
    - Mutation endpoints (set/update/clear TTL, set defaults, hold/unhold, restore, live cleanup, create/update/run pipeline): `retention:write` / `pipeline:write` (and theater/project ownership or admin role check).
    - Update `src/uservice/security/routes.py` token issuance so commander/admin tokens include `retention:read`, `retention:write`, `pipeline:read`, `pipeline:write`, while operator/analyst tokens include read/dry-run scopes.
- **Rationale**: Matches ISC's existing OAuth 2.1 scope middleware (`src/uservice/security/middleware.py`) and enforces `FR-012` without weakening fail-closed auth.
- **Alternatives considered**:
  - *Reusing `analytics:read` for all retention/pipeline writes*: Rejected because it would let read-only analysts trigger live purges or alter pipeline resource caps.

## 5. Tactical Dashboard UI Integration

- **Decision**: Extend `src/dashboard/index.html` and add modular vanilla JS controllers (`src/dashboard/js/retention.js` and `src/dashboard/js/pipelines.js`) following ISC's existing zero-build-step dashboard architecture:
  - **Retention & TTL Panel**: Theater retention summary cards (Active, Expiring <24h, Held, Soft-Deleted, Tombstones), dataset table with inline TTL policy editor (`ttl_expression`, `granularity`, `timestamp_column`, `grace_period`), Hold/Unhold button with reason prompt, Restore button for `SOFT_DELETED` items, Dry-Run Cleanup Preview modal + Live Cleanup trigger, and Cleanup Audit History table.
  - **Pipelines & Resource Limits Panel**: Pipeline list showing `default_cpu_limit` / `default_memory_limit`, Create/Update pipeline resource defaults form, Trigger Run modal with optional per-run `cpu_limit` and `memory_limit` overrides, and Run History table displaying requested vs. effective limits, `CLAMPED` badge, and highlighted OOM diagnostic banner (`exit_code: 137` / `oom_killed: true`).
- **Rationale**: Directly implements Q2 (Option A) and `FR-001`/`FR-011` using the same lightweight HTML/CSS/JS architecture as the existing AAR Replay UI (`src/dashboard/js/`), adding zero frontend build dependencies.
- **Alternatives considered**:
  - *Separate SPA framework*: Rejected to avoid build-chain overhead and stay consistent with `src/dashboard/`.

## 6. Documentation Reconciliation & Deprecated PDF Removal

- **Decision**:
  - Update `docs/analysis/compatibility_with_pmdl.md`: bump date to December 2026, update partner version to `PMDL v0.3.0`, replace all outdated pre-integration "Current State in ISC" descriptions with the verified implemented baseline (specs `005`–`013`), and add full architectural blueprints, sequence diagrams, pros/cons, and host resource-budget sections for PMDL v0.2.0 TTL/Cleanup and v0.3.0 Pipeline Resource Limits.
  - Update `docs/system_architecture.md`, `docs/deployment.md`, and `docs/README.md` to document `pmdl_api` / `pmdl_postgres` / `pmdl_redis`, `/api/v1/retention` and `/api/v1/pipelines` C2 facade endpoints, host RAM/CPU resource-cap configuration, and updated cross-links.
  - Delete `docs/Intent-Swarm-Commander-Architecture.pdf` and remove the PDF download callout from `docs/README.md` (and any obsolete references to it) per Q5 clarification.
- **Rationale**: Implements User Story 4, `FR-014`, `FR-015`, `SC-007`, and Q5 clarification cleanly.

## 7. Hermetic Testing Strategy (Constitution Principles VI & VII)

- **Decision**:
  - **Unit tests** (`tests/unit/test_retention_facade.py`, `tests/unit/test_pipeline_facade.py`): Use `httpx.MockTransport` / `respx` to verify all request payloads, validation errors (`400`/`422`), conflict errors (`409`), fail-fast `503` on PMDL unreachability, scope enforcement (`403`), and AAR read-time TTL clamping with zero outbound network calls.
  - **Contract tests** (`tests/contract/test_pmdl_v03_contracts.py`): Validate Pydantic request/response schemas against PMDL v0.2.0 (`009`) and v0.3.0 (`010`) canonical JSON fixtures.
  - **Integration tests** (`tests/integration/test_pmdl_retention_pipeline.py`): Exercise ISC FastAPI `TestClient` / `AsyncClient` end-to-end across `/api/v1/retention/*`, `/api/v1/pipelines/*`, and `/api/v1/analytics/aar` with deterministic `respx` PMDL control-plane fixtures.
  - **Dashboard E2E tests** (`tests/e2e/pmdl_governance.spec.js`): Verify Retention and Pipeline panels in Playwright against mocked/stubbed backend responses.
- **Rationale**: 100% hermetic, zero live outbound network calls, zero mocks in `src/`.
