# Implementation Plan: PMDL v0.3 Feature Integration & Documentation Update

**Branch**: `014-pmdl-feature-integration` | **Date**: 2026-12-30 | **Spec**: [spec.md](spec.md)

**Input**: Feature specification from `/specs/014-pmdl-feature-integration/spec.md`

## Summary

Integrate Poor Man's Defense Lakehouse (PMDL) v0.2.0 (Dataset & Query Data TTL Retention Management, Two-Stage Soft-Delete, Retention Holds, Automated Cleanup) and v0.3.0 (Customizable Pipeline CPU/Memory Limits, Administrator Hard Caps, OOM Diagnostics) into Intent-Swarm-Commander (ISC v0.2.0), and reconcile ISC's Markdown documentation suite while deleting the deprecated printable Architecture PDF.

**Technical Approach (Hybrid Control/Data Plane)**:
1. Co-locate PMDL's control-plane service (`pmdl_api` on port `8001`, with isolated `pmdl_postgres` on `5433` and `pmdl_redis` on `6379`) on ISC's `c2-shared-net` Docker bridge network while sharing `pmdl_mosquitto`, `pmdl_minio`, `pmdl_memgraph`, and `isc_temporal`.
2. Add a single-path async `PmdlControlPlaneClient` (`httpx.AsyncClient`) and two new `uservice-template` DDD domains in ISC (`src/uservice/retention/` and `src/uservice/pipeline/`) behind ISC's unified FastAPI C2 gateway with OAuth 2.1 scope enforcement (`retention:read`, `retention:write`, `pipeline:read`, `pipeline:write`) and strict fail-fast `503` error handling (`PmdlUnavailableError`).
3. Auto-configure event-timestamp TTL (`30d`, `TIMESTAMP_COLUMN`, `timestamp`) for `swarm_telemetry` upon theater initialization and enforce transparent read-time TTL cutoffs in `AnalyticsFacade.run_aar`.
4. Add Retention & TTL and Pipeline Resource Limits panels to the Tactical Dashboard (`src/dashboard/index.html`, `src/dashboard/js/retention.js`, `src/dashboard/js/pipelines.js`).
5. Reconcile `docs/analysis/compatibility_with_pmdl.md`, `docs/system_architecture.md`, `docs/deployment.md`, and `docs/README.md` to ISC v0.2.0 + PMDL v0.3.0, and delete `docs/Intent-Swarm-Commander-Architecture.pdf` and all references to it.

## Technical Context

**Language/Version**: Python 3.11+ (ISC backend), Vanilla ES2022 JavaScript / HTML5 / CSS3 (Tactical Dashboard UI)  
**Primary Dependencies**: FastAPI, Pydantic v2, `httpx` (async control-plane client), SQLAlchemy/asyncpg, DuckDB, `respx` (hermetic HTTP mocking in `tests/`), Playwright (dashboard E2E tests)  
**Storage**: PMDL control-plane PostgreSQL (`pmdl_postgres` on host `5433`) and Redis (`pmdl_redis` on `6379`) as system of record for retention policies, cleanup audit logs, and pipeline runs; shared MinIO (`9000`) Parquet archive and Memgraph (`7687`) tactical knowledge graph; ISC PostgreSQL (`5432`) unchanged  
**Testing**: `pytest` + `pytest-asyncio` + `respx` (contract, unit, integration — 100% hermetic, zero live outbound network calls); Playwright (`tests/e2e/pmdl_governance.spec.js`)  
**Target Platform**: Single commodity Linux host / tactical edge VM (16–32 GB RAM, Docker Compose v2.20+)  
**Project Type**: Unified C2 web-service microservice backend (`uservice-template` DDD) + zero-build Tactical Dashboard frontend + Markdown documentation suite  
**Performance Goals**: TTL policy & hold operations `< 2s` (`SC-001`); dry-run preview across up to 1,000 datasets `< 5s` (`SC-004`); over-cap pipeline rejection `< 1s` (`SC-005`); AAR replay queries remain `< 2s` with read-time TTL enforcement  
**Constraints**: Total single-host idle footprint within tactical RAM budget (`< 12 GB` for PMDL + ISC baseline); strict fail-fast when PMDL control plane is unreachable (zero silent fallbacks); zero mocks or conditional `ImportError` guards in `src/`; post-build Docker image cleanup required  
**Scale/Scope**: 2 new backend domains (`retention`, `pipeline`), 14 new C2 facade REST endpoints, 1 extended analytics endpoint (`/api/v1/analytics/aar`), 2 new Tactical Dashboard UI panels, 4 reconciled Markdown docs, 1 deleted PDF artifact

## Constitution Check

*GATE: Must pass before Phase 0 research. Re-check after Phase 1 design.*

| Principle | Pre-Research Gate | Post-Design Re-Check | Evidence / Alignment |
|---|---|---|---|
| **I. Cone of Uncertainty (LTV)** | PASS | PASS | Directly strengthens `PMDL_C4ISR_Lakehouse_Integration` and `Common_Operational_Picture_AAR_Replay` toward Node Point `Shared_Operational_Picture` (Q4 2027) by adding governed retention, auditability, and bounded compute. |
| **II. Cynefin Domain Assessment** | PASS | PASS | Logged `014-pmdl-feature-integration` as **Complicated** via `.agents/skills/cynefin-domain-assessor/scripts/assess_domain.py` (`cynefin.db`). Full analytical planning applies. |
| **III. Execution via OODA Loops** | PASS | PASS | Feature is decomposed into 4 independently testable slices (US1 TTL/Read-Time, US2 Holds/Soft-Delete/Cleanup, US3 Pipeline Resource Limits/OOM, US4 Docs Reconciliation). |
| **IV. Guard Against False Cones** | PASS | PASS | Avoids duplicating PMDL's engine or adopting heavyweight JVM tooling; reuses PMDL's zero-JVM C++/Go/Python control plane. |
| **V. Script Organization** | PASS | PASS | No one-off scripts created in repo root; any helper scripts live strictly under `scripts/`. |
| **VI. Production Code Purity & Test Isolation** | PASS | PASS | Zero mocks/stubs in `src/`. All PMDL HTTP interactions in `tests/` are hermetically mocked via `respx` / `httpx.MockTransport` with zero live outbound calls. |
| **VII. Single-Path Success Logic** | PASS | PASS | Unconditional top-level imports (`httpx`, `pydantic`, `fastapi`). Zero `*_AVAILABLE` flags or degraded fallbacks: unreachable PMDL raises `PmdlUnavailableError` → HTTP `503` immediately. |
| **VIII. Docker Image Lifecycle & Disk Hygiene** | PASS | PASS | `quickstart.md` and deployment workflow explicitly require removing superseded/dangling Docker images (`docker image prune -f`) after any container rebuild. |

## Project Structure

### Documentation (this feature)

```text
specs/014-pmdl-feature-integration/
├── plan.md                                  # This file (/speckit-plan output)
├── research.md                              # Phase 0 architectural decisions & trade-offs
├── data-model.md                            # Phase 1 Pydantic domain models & state transitions
├── quickstart.md                            # Phase 1 hermetic & stack validation guide
├── contracts/
│   └── isc_pmdl_api_contracts.md            # Phase 1 ISC unified C2 REST API contracts
├── checklists/
│   └── requirements.md                      # Specification quality checklist (16/16 passing)
└── tasks.md                                 # Phase 2 output (/speckit-tasks — not created here)
```

### Source Code (repository root)

```text
src/
├── uservice/
│   ├── main.py                              # Register retention_router, pipeline_router, PmdlUnavailableError (503), telemetry TTL init
│   ├── base/
│   │   └── pmdl_client.py                   # Shared async PmdlControlPlaneClient + PmdlUnavailableError / PmdlValidationError / PmdlConflictError
│   ├── security/
│   │   ├── proxy.py                         # Add /api/v1/retention and /api/v1/pipelines to _DIRECT_PREFIXES
│   │   └── routes.py                        # Issue retention:read/write and pipeline:read/write scopes
│   ├── analytics/
│   │   └── facade/analytics.py              # Enforce read-time TTL cutoff & fail-fast via RetentionFacade before DuckDB AAR queries
│   ├── smeac/
│   │   └── operations/copilot.py            # Enforce read-time TTL cutoff & fail-fast via RetentionFacade during AI SMEAC drafting
│   ├── threat/
│   │   └── facade/threat.py                 # Enforce read-time TTL cutoff & fail-fast via RetentionFacade during target lineage lookups
│   ├── retention/                           # New uservice-template domain (PMDL v0.2.0)
│   │   ├── __init__.py
│   │   ├── api/routes.py                    # /api/v1/retention/* routes (9 endpoints)
│   │   ├── facade/retention.py              # RetentionFacade (RBAC, theater isolation, swarm_telemetry auto-init)
│   │   ├── models/contract/retention.py     # Pydantic v2 request/response contracts
│   │   └── operations/pmdl_retention.py     # PMDL retention endpoint adapter operations
│   └── pipeline/                            # New uservice-template domain (PMDL v0.3.0)
│       ├── __init__.py
│       ├── api/routes.py                    # /api/v1/pipelines/* routes (5 endpoints)
│       ├── facade/pipeline.py               # PipelineFacade (RBAC, theater isolation, OOM hydration)
│       ├── models/contract/pipeline.py      # Pydantic v2 pipeline & resource-limit contracts
│       └── operations/pmdl_pipeline.py      # PMDL pipeline endpoint adapter operations
└── dashboard/
    ├── index.html                           # Add Retention & TTL tab and Pipelines & Resource Limits tab
    └── js/
        ├── retention.js                     # Retention summary, TTL editor, Hold/Unhold, Restore, Dry-Run/Live Cleanup & Audit UI
        └── pipelines.js                     # Pipeline list, default/per-run CPU+RAM form, CLAMPED badge, OOM diagnostic banner

docker-compose.yml                           # Add pmdl_postgres (5433), pmdl_redis (6379), pmdl_api (8001, /health check, mem_limit bounds) + PMDL_API_URL env
.env.example                                 # Add PMDL_API_URL, PMDL_API_TOKEN, ISC_TELEMETRY_DEFAULT_TTL, DOCKER_RUNNER_* vars

docs/
├── README.md                                # Update index, remove Intent-Swarm-Commander-Architecture.pdf callout
├── system_architecture.md                   # Document PMDL control-plane facade, retention & pipeline domains
├── deployment.md                            # Document pmdl_api/pmdl_postgres/pmdl_redis ports, RAM/CPU cap settings
├── analysis/
│   └── compatibility_with_pmdl.md           # Reconcile ISC v0.2.0 + PMDL v0.3.0 baseline & new feature blueprints
└── [DELETE] Intent-Swarm-Commander-Architecture.pdf

tests/
├── contract/
│   └── test_pmdl_v03_contracts.py           # Contract validation against PMDL v0.2.0 & v0.3.0 schemas
├── unit/
│   ├── test_retention_facade.py             # RetentionFacade, auto-init, RBAC, fail-fast 503, AAR TTL clamping
│   └── test_pipeline_facade.py              # PipelineFacade, cap rejection/clamping, OOM exit-137 hydration, fail-fast 503
├── integration/
│   └── test_pmdl_retention_pipeline.py      # End-to-end FastAPI router + respx PMDL fixtures + AAR TTL enforcement
└── e2e/
    └── pmdl_governance.spec.js              # Playwright Tactical Dashboard UI tests for Retention & Pipeline panels
```

**Structure Decision**: Follows ISC's established `uservice-template` DDD backend structure (`src/uservice/<domain>/{api,facade,models,operations}`) and zero-build Tactical Dashboard (`src/dashboard/js/`), ensuring seamless alignment with `.agents/agents/uservice-arch-reviewer`.

## Complexity Tracking

No Constitution violations — all 8 principles pass without exceptions.
