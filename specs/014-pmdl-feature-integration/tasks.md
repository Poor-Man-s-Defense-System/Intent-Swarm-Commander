# Tasks: PMDL v0.3 Feature Integration & Documentation Update

**Input**: Design documents from `/specs/014-pmdl-feature-integration/`

**Prerequisites**: [plan.md](plan.md) (required), [spec.md](spec.md) (required for user stories), [research.md](research.md), [data-model.md](data-model.md), [contracts/isc_pmdl_api_contracts.md](contracts/isc_pmdl_api_contracts.md), [quickstart.md](quickstart.md)

**Tests**: Hermetic contract, unit, integration, and Playwright E2E test tasks are included to satisfy `FR-013`, Constitution Principle VI (Hermetic Test Verification), and `quickstart.md` validation criteria.

**Organization**: Tasks are grouped by user story to enable independent implementation and testing of each story.

## Format: `[ID] [P?] [Story] Description`

- **[P]**: Can run in parallel (different files, no dependencies)
- **[Story]**: Which user story this task belongs to (`[US1]`, `[US2]`, `[US3]`, `[US4]`)
- Include exact file paths in descriptions

---

## Phase 1: Setup (Shared Infrastructure)

**Purpose**: Create domain package scaffolding and co-located PMDL control-plane stack configuration

- [X] T001 Create `uservice-template` package directories and `__init__.py` files for `src/uservice/retention/{api,facade,models/contract,operations}` and `src/uservice/pipeline/{api,facade,models/contract,operations}`
- [X] T002 [P] Add `pmdl_postgres` (host port `5433`, `mem_limit: 512m`), `pmdl_redis` (host port `6379`, `mem_limit: 256m`), and `pmdl_api` (host port `8001`, `mem_limit: 1536m`, `/health` healthcheck, connected to `c2-shared-net`, shared `pmdl_minio`, `pmdl_memgraph`, `pmdl_mosquitto`, `isc_temporal`) with `depends_on: pmdl_api: condition: service_healthy` on `backend`, plus `PMDL_API_URL`, `PMDL_API_TOKEN`, and `ISC_TELEMETRY_DEFAULT_TTL` backend environment variables in `docker-compose.yml`
- [X] T003 [P] Document `PMDL_API_URL`, `PMDL_API_TOKEN`, `ISC_TELEMETRY_DEFAULT_TTL`, `DOCKER_RUNNER_DEFAULT_CPU`, `DOCKER_RUNNER_DEFAULT_MEMORY`, `DOCKER_RUNNER_MAX_CPU`, `DOCKER_RUNNER_MAX_MEMORY`, and `DOCKER_RUNNER_RESOURCE_OVERFLOW_POLICY` in `.env.example`
- [X] T004 [P] Ensure `respx` test dependency is declared for hermetic HTTP mocking in `requirements.txt`

---

## Phase 2: Foundational (Blocking Prerequisites)

**Purpose**: Core shared PMDL control-plane client, fail-fast exception hierarchy, proxy bypass prefixes, and OAuth 2.1 scopes required by all user stories

**⚠️ CRITICAL**: No user story implementation can begin until this phase is complete

- [X] T005 Implement shared async `PmdlControlPlaneClient` (using unconditional top-level `httpx.AsyncClient` with `PMDL_API_URL` and Bearer/Basic auth header forwarding) and typed `PmdlUnavailableError`, `PmdlValidationError`, `PmdlConflictError`, and `PmdlNotFoundError` exceptions in `src/uservice/base/pmdl_client.py`
- [X] T006 [P] Add `/api/v1/retention` and `/api/v1/pipelines` to `_DIRECT_PREFIXES` so central C2 routers handle them directly in `src/uservice/security/proxy.py`
- [X] T007 [P] Add `retention:read`, `retention:write`, `pipeline:read`, and `pipeline:write` scopes to role/token issuance in `src/uservice/security/routes.py`
- [X] T008 Register `PmdlUnavailableError` exception handler (returning HTTP `503 Service Unavailable` with `{"error": "pmdl_unavailable", "detail": ...}`), initialize shared `PmdlControlPlaneClient` in `lifespan`, and close it cleanly on shutdown in `src/uservice/main.py`

**Checkpoint**: Foundation ready — user story implementation can now begin in parallel

---

## Phase 3: User Story 1 - Mission Telemetry, Snapshot & Query Data Retention Governance (Priority: P1) 🎯 MVP

**Goal**: Enable authorized operators to configure, inspect, update, and clear dataset and query-data TTL policies through ISC's unified C2 backend and Tactical Dashboard UI, auto-configure event-timestamp TTL (`30d`, `TIMESTAMP_COLUMN`, `timestamp`) for `swarm_telemetry`, and enforce transparent read-time TTL filtering with strict fail-fast semantics in AAR queries.

**Independent Test**: Set a TTL policy on a theater telemetry dataset and on AAR query defaults, verify metadata reflects the active policy and `swarm_telemetry` defaults to event-timestamp pruning, confirm expired/soft-deleted telemetry is excluded from `/api/v1/analytics/aar` at read time, and confirm HTTP `503` fail-fast when PMDL is unreachable.

### Tests for User Story 1

- [X] T009 [P] [US1] Write contract tests validating `DatasetTTLSetRequest`, `DatasetRetentionState`, `ProjectTTLDefaultsRequest`, and `ProjectRetentionSummary` against PMDL v0.2.0 JSON fixtures in `tests/contract/test_pmdl_v03_contracts.py`
- [X] T010 [P] [US1] Write hermetic unit tests (with `respx`) covering `RetentionFacade` TTL CRUD, `swarm_telemetry` event-timestamp auto-initialization, scope/theater RBAC enforcement, AAR read-time TTL cutoff clamping, and strict fail-fast `503` in `tests/unit/test_retention_facade.py`

### Implementation for User Story 1

- [X] T011 [P] [US1] Define Pydantic v2 retention enumerations and request/response contracts (`StorageTier`, `TTLGranularity`, `TTLTargetScope`, `QueryArtifactType`, `DatasetLifecycleStatus`, `DatasetTTLSetRequest`, `DatasetRetentionState`, `ProjectTTLDefaultsRequest`, `ProjectRetentionSummary`, `RetentionHoldRequest`, `DatasetRestoreRequest`, `CleanupTriggerRequest`, `CleanupAuditRecord`) in `src/uservice/retention/models/contract/retention.py`
- [X] T012 [US1] Implement PMDL retention adapter operations (`get_summary`, `get_dataset_ttl`, `set_dataset_ttl`, `clear_dataset_ttl`, `set_project_defaults`) using `PmdlControlPlaneClient` in `src/uservice/retention/operations/pmdl_retention.py`
- [X] T013 [US1] Implement `RetentionFacade` (subclassing `DomainFacade`) with `retention:read`/`retention:write` scope checks, `assert_project_access(project_id)`, and idempotent `ensure_swarm_telemetry_ttl(project_id)` (`30d`, `TIMESTAMP_COLUMN`, `timestamp`, `24h` grace) in `src/uservice/retention/facade/retention.py`
- [X] T014 [US1] Implement `/api/v1/retention/projects/{project_id}/summary`, `/datasets/{dataset_id}/ttl` (`GET`/`PUT`/`DELETE`), and `/defaults` (`PUT`) routes with HTTP `400`/`403`/`422`/`503` mapping in `src/uservice/retention/api/routes.py`
- [X] T015 [US1] Register `retention_router` under `/api/v1` and invoke `ensure_swarm_telemetry_ttl` for `DEFAULT_PROJECT_ID` via injectable `app.state.pmdl_client` during startup (idempotently once `pmdl_api` is healthy, without breaking isolated test apps that override `app.state.pmdl_client`) in `src/uservice/main.py`
- [X] T016 [US1] Integrate `RetentionFacade.get_dataset_ttl` into `AnalyticsFacade.run_aar` to exclude `SOFT_DELETED`/`EXPIRED`/`PURGED` datasets, clamp `from_ts` to `now_utc - effective_ttl_seconds` for `TIMESTAMP_COLUMN` datasets, expose `ttl_enforced`/`ttl_cutoff_ts` metadata, and propagate `PmdlUnavailableError` (`503`) fail-fast in `src/uservice/analytics/facade/analytics.py`
- [X] T017 [US1] Integrate `RetentionFacade.get_dataset_ttl` read-time TTL filtering and strict fail-fast `PmdlUnavailableError` (`503`) enforcement into AI-assisted SMEAC drafting (`src/uservice/smeac/operations/copilot.py`) and target lineage lookups (`src/uservice/threat/facade/threat.py`), with matching `respx` unit tests in `tests/unit/test_retention_facade.py`
- [X] T018 [P] [US1] Add Retention & TTL navigation tab, theater summary cards, dataset TTL policy editor, and theater/tier/query-data default TTL form (`PUT /defaults`) in `src/dashboard/index.html` and `src/dashboard/js/retention.js`

**Checkpoint**: User Story 1 (MVP) is complete and independently testable via hermetic tests and the Tactical Dashboard UI.

---

## Phase 4: User Story 2 - Investigative Retention Holds, Soft-Delete Recovery & Automated Cleanup (Priority: P1)

**Goal**: Expose PMDL's investigative Retention Holds, two-stage soft-delete restoration, on-demand dry-run cleanup previews, live cleanup triggers, and immutable cleanup audit history through ISC's unified C2 backend and Tactical Dashboard UI.

**Independent Test**: Place and release a retention hold on a dataset, verify dry-run preview reports held items as skipped without deleting data, restore a `SOFT_DELETED` dataset explicitly (and verify `409 Conflict` on already-`PURGED` items), trigger live cleanup with owner scope (`retention:write`) while verifying read-only operators are blocked (`403`), and inspect cleanup audit history.

### Implementation for User Story 2

- [X] T019 [US2] Add PMDL retention adapter operations for dataset/theater hold toggle, soft-delete restore, dry-run/live cleanup trigger, and cleanup audit run history in `src/uservice/retention/operations/pmdl_retention.py`
- [X] T020 [US2] Extend `RetentionFacade` with `set_dataset_hold`, `set_project_hold`, `restore_dataset`, `trigger_cleanup` (requiring `retention:read` for `dry_run=True` and `retention:write` for `dry_run=False`), and `list_cleanup_runs` in `src/uservice/retention/facade/retention.py`
- [X] T021 [US2] Add `PUT /datasets/{dataset_id}/hold`, `PUT /hold`, `POST /datasets/{dataset_id}/restore` (mapping `PmdlConflictError` to HTTP `409`), `POST /cleanup`, and `GET /cleanup/runs` routes in `src/uservice/retention/api/routes.py`
- [X] T022 [US2] Extend Retention & TTL Dashboard panel with dataset and theater-wide Hold/Unhold actions (with reason prompt), Restore action for `SOFT_DELETED` datasets, Dry-Run Cleanup Preview modal, Live Cleanup trigger, and Cleanup Audit History table in `src/dashboard/index.html` and `src/dashboard/js/retention.js`
- [X] T023 [P] [US2] Add unit tests for hold/unhold, explicit/implicit restore, `409 Conflict` on purged restore, dry-run vs. live cleanup RBAC split, and audit history in `tests/unit/test_retention_facade.py`
- [X] T024 [P] [US2] Create end-to-end FastAPI integration tests covering `/api/v1/retention/*` workflows and AAR/SMEAC/lineage read-time TTL enforcement against `respx` PMDL fixtures in `tests/integration/test_pmdl_retention_pipeline.py`

**Checkpoint**: User Stories 1 and 2 are both complete and independently testable.

---

## Phase 5: User Story 3 - Resource-Bounded Tactical Data Pipelines & OOM Observability (Priority: P2)

**Goal**: Integrate PMDL v0.3.0 customizable CPU and memory limits, per-pipeline defaults, per-run overrides, administrator hard caps (`reject`/`clamp`), minimum operational floors, and explicit OOM (`exit_code: 137`) diagnostics into ISC's unified C2 backend and Tactical Dashboard UI.

**Independent Test**: Create/update a pipeline with default CPU/memory limits, trigger runs with omitted overrides, within-cap overrides, over-cap requests under `reject` (`400`) and `clamp` (`resource_clamped: true`), and an OOM-killed run (`exit_code: 137`), verifying run history and Dashboard UI accurately display effective limits, `CLAMPED` badges, and explicit OOM diagnostics.

### Tests for User Story 3

- [X] T025 [P] [US3] Extend contract tests with `PipelineCreateRequest`, `PipelineUpdateRequest`, `PipelineResponse`, `PipelineRunTriggerRequest`, and `PipelineRunAllocationResponse` (including clamped and OOM exit-137 payloads) in `tests/contract/test_pmdl_v03_contracts.py`
- [X] T026 [P] [US3] Write hermetic unit tests (with `respx`) covering `PipelineFacade` CRUD, CPU/memory floor validation (`>= 0.1` cores, `>= 64m`), over-cap rejection (`400`), clamped runs (`resource_clamped: true`), OOM diagnostic hydration (`exit_code: 137`), scope RBAC, and fail-fast `503` in `tests/unit/test_pipeline_facade.py`

### Implementation for User Story 3

- [X] T027 [P] [US3] Define Pydantic v2 pipeline contracts (`PipelineStage`, `PipelineRunStatus`, `ResourceResolutionSource`, `PipelineCreateRequest`, `PipelineUpdateRequest`, `PipelineResponse`, `PipelineRunTriggerRequest`, `PipelineRunAllocationResponse`) with CPU floor (`>= 0.1`) and memory unit/floor (`>= 64m`) validators in `src/uservice/pipeline/models/contract/pipeline.py`
- [X] T028 [US3] Implement PMDL pipeline adapter operations (`list_pipelines`, `create_pipeline`, `update_pipeline`, `trigger_pipeline_run`, `list_pipeline_runs`) using `PmdlControlPlaneClient` in `src/uservice/pipeline/operations/pmdl_pipeline.py`
- [X] T029 [US3] Implement `PipelineFacade` (subclassing `DomainFacade`) with `pipeline:read`/`pipeline:write` scope enforcement, `assert_project_access(project_id)`, and OOM (`exit_code == 137` / `details.oom_killed`) diagnostic hydration in `src/uservice/pipeline/facade/pipeline.py`
- [X] T030 [US3] Implement `/api/v1/pipelines/projects/{project_id}` (`GET`/`POST`), `/{pipeline_id}` (`PUT`), `/{pipeline_id}/run` (`POST`), and `/{pipeline_id}/runs` (`GET`) routes in `src/uservice/pipeline/api/routes.py`
- [X] T031 [US3] Register `pipeline_router` under `/api/v1` in `src/uservice/main.py`
- [X] T032 [P] [US3] Add Pipelines & Resource Limits tab markup in `src/dashboard/index.html` and implement pipeline list, default CPU/memory form, run trigger modal with per-run overrides, `CLAMPED` badge, and OOM diagnostic banner in `src/dashboard/js/pipelines.js`
- [X] T033 [US3] Extend FastAPI integration tests with `/api/v1/pipelines/*` create, update, run (default, override, clamped, OOM exit-137, over-cap `400`, fail-fast `503`), and run history scenarios in `tests/integration/test_pmdl_retention_pipeline.py`

**Checkpoint**: User Story 3 is complete and independently testable.

---

## Phase 6: User Story 4 - Reconciled PMDL Integration & Architecture Documentation (Priority: P2)

**Goal**: Reconcile ISC's Markdown integration analysis, system architecture, deployment guide, and documentation hub to the verified ISC v0.2.0 + PMDL v0.3.0 baseline (including retention governance and pipeline resource limits), and delete the deprecated printable Architecture PDF and all references to it.

**Independent Test**: Verify `docs/Intent-Swarm-Commander-Architecture.pdf` is deleted with zero remaining references in `docs/`, confirm all four Markdown guides accurately reflect ISC v0.2.0 + PMDL v0.3.0 with zero outdated pre-integration claims, and confirm all cross-document links resolve.

### Implementation for User Story 4

- [X] T034 [P] [US4] Reconcile `docs/analysis/compatibility_with_pmdl.md`: update date and partner version to `PMDL v0.3.0`, replace outdated pre-integration "Current State in ISC" sections with implemented baseline (specs `005`–`013`), and add architectural blueprints, sequence/Mermaid diagrams (using quoted labels & `subgraph ID ["Title"]`), trade-offs, and host resource-budget sections for PMDL v0.2.0 TTL/Cleanup and v0.3.0 Pipeline Resource Limits
- [X] T035 [P] [US4] Update `docs/system_architecture.md` to document the Hybrid Control/Data Plane (`PmdlControlPlaneClient`), new `retention` and `pipeline` DDD domains, `/api/v1/retention/*` and `/api/v1/pipelines/*` unified C2 facade endpoints, read-time TTL enforcement in AAR/SMEAC/lineage, and strict fail-fast `503` semantics
- [X] T036 [P] [US4] Update `docs/deployment.md` to document `pmdl_api` (`8001`), `pmdl_postgres` (`5433`), and `pmdl_redis` (`6379`) services, container memory limits, updated port allocation matrix, `PMDL_API_URL` / `ISC_TELEMETRY_DEFAULT_TTL` / `DOCKER_RUNNER_*` cap environment variables, single-host RAM budget safeguards, and post-build Docker image cleanup (`Constitution Principle VIII`)
- [X] T037 [US4] Delete `docs/Intent-Swarm-Commander-Architecture.pdf` and update `docs/README.md` to remove the printable PDF download callout and update the documentation index and architecture summary for ISC v0.2.0 + PMDL v0.3.0
- [X] T038 [US4] Audit `docs/` to verify zero remaining references to `Intent-Swarm-Commander-Architecture.pdf`, zero outdated pre-integration claims, and valid cross-document links

**Checkpoint**: User Story 4 is complete — all Markdown documentation is synchronized and the deprecated PDF is removed.

---

## Phase 7: Polish & Cross-Cutting Concerns

**Purpose**: End-to-end UI verification, architecture review, Constitution purity checks, and quickstart validation

- [X] T039 [P] Add Playwright Tactical Dashboard E2E tests covering Retention & TTL panel (summary, TTL edit, theater/query defaults, dataset & theater hold/unhold, restore, dry-run preview, audit history) and Pipelines panel (create/update defaults, trigger run overrides, `CLAMPED` badge, OOM banner) in `tests/e2e/pmdl_governance.spec.js`
- [X] T040 Run full hermetic pytest suite (`tests/contract/test_pmdl_v03_contracts.py`, `tests/unit/test_retention_facade.py`, `tests/unit/test_pipeline_facade.py`, `tests/integration/test_pmdl_retention_pipeline.py`) and verify zero outbound network calls and 100% pass rate
- [X] T041 Run Playwright E2E suite (`npx playwright test tests/e2e/pmdl_governance.spec.js`) and verify all dashboard governance scenarios pass
- [X] T042 Run Constitution purity, resource-budget & architecture verification: check `src/` for zero mocks/stubs, zero `try/except ImportError` or `*_AVAILABLE` guards, verify `docker-compose.yml` PMDL container memory bounds stay within the single-host RAM budget (`SC-006`), invoke `.agents/agents/uservice-arch-reviewer` against `src/uservice/retention/` and `src/uservice/pipeline/`, and run `quickstart.md` validation commands (plus `docker image prune -f` if any Docker images were rebuilt)

---

## Dependencies & Execution Order

### Phase Dependencies

- **Setup (Phase 1)**: No dependencies — can start immediately (`T001`–`T004`).
- **Foundational (Phase 2)**: Depends on Setup (`T001`) — BLOCKS User Stories 1, 2, and 3 (`T005`–`T008`).
- **User Story 1 (Phase 3 — P1 🎯 MVP)**: Depends on Foundational (`T005`–`T008`).
- **User Story 2 (Phase 4 — P1)**: Depends on User Story 1 retention scaffolding (`T011`–`T014`) as it extends the same `retention` domain and UI panel.
- **User Story 3 (Phase 5 — P2)**: Depends only on Foundational (`T005`–`T008`) — can run completely in parallel with User Stories 1 & 2!
- **User Story 4 (Phase 6 — P2)**: Documentation reconciliation (`T033`–`T037`) can run in parallel with User Stories 1–3 and be finalized once code endpoints/env vars are confirmed.
- **Polish (Phase 7)**: Depends on all desired user stories being complete (`T038`–`T041`).

### Parallel Opportunities

- **Setup**: `T002`, `T003`, `T004` can all run in parallel after `T001`.
- **Foundational**: `T006` and `T007` can run in parallel with `T005`.
- **Across User Stories (after Phase 2)**:
  - Stream A: US1 (`T009`–`T018`) → US2 (`T019`–`T024`)
  - Stream B: US3 (`T025`–`T033`)
  - Stream C: US4 (`T034`–`T038`)
- **Within US1**: `T009`, `T010`, `T011`, and `T018` (markup/skeleton) can run in parallel.
- **Within US3**: `T025`, `T026`, `T027`, and `T032` can run in parallel.
- **Within US4**: `T034`, `T035`, and `T036` can run in parallel.

---

## Parallel Example: After Phase 2 Foundational

```bash
# Stream A (US1 Retention MVP):
Task: "T009 [P] [US1] Contract tests in tests/contract/test_pmdl_v03_contracts.py"
Task: "T011 [P] [US1] Retention contracts in src/uservice/retention/models/contract/retention.py"

# Stream B (US3 Pipeline Resource Limits):
Task: "T026 [P] [US3] Pipeline facade unit tests in tests/unit/test_pipeline_facade.py"
Task: "T027 [P] [US3] Pipeline contracts in src/uservice/pipeline/models/contract/pipeline.py"

# Stream C (US4 Documentation Reconciliation):
Task: "T034 [P] [US4] Reconcile docs/analysis/compatibility_with_pmdl.md"
Task: "T035 [P] [US4] Update docs/system_architecture.md"
Task: "T036 [P] [US4] Update docs/deployment.md"
```

---

## Implementation Strategy

### MVP First (User Story 1 Only)

1. Complete Phase 1: Setup (`T001`–`T004`)
2. Complete Phase 2: Foundational (`T005`–`T008`)
3. Complete Phase 3: User Story 1 (`T009`–`T018`)
4. **STOP and VALIDATE**: Run `pytest tests/contract/test_pmdl_v03_contracts.py tests/unit/test_retention_facade.py` to confirm TTL governance, `swarm_telemetry` event-timestamp auto-init, AAR/SMEAC/lineage read-time TTL enforcement, and fail-fast `503`.

### Incremental Delivery

1. Setup + Foundational → Shared `PmdlControlPlaneClient`, scopes, proxy bypass, fail-fast `503` ready
2. Add User Story 1 → Per-dataset/query TTL governance + AAR/SMEAC/lineage read-time enforcement + Dashboard TTL view (MVP)
3. Add User Story 2 → Retention Holds, Soft-Delete Restore, Dry-Run/Live Cleanup & Audit History
4. Add User Story 3 → Resource-Bounded Tactical Data Pipelines & OOM Observability
5. Add User Story 4 → Reconciled Markdown Documentation Suite & Deprecated PDF Deletion
6. Polish (`T039`–`T042`) → Playwright E2E, full hermetic pytest, `uservice-arch-reviewer`, resource-budget & Constitution purity verification


---

## Phase 8: Convergence

**Purpose**: Close remaining partial gaps identified during `/speckit-converge` assessment

- [X] T043 Add an Update Pipeline default CPU/memory form (`PUT /api/v1/pipelines/projects/{project_id}/{pipeline_id}`) to the Pipelines & Resource Limits panel in `src/dashboard/index.html` and `src/dashboard/js/pipelines.js`, with Playwright E2E coverage in `tests/e2e/pmdl_governance.spec.js` per FR-009 (partial)
- [X] T044 Reconcile remaining outdated pre-integration "Current State in ISC" references (lines 41, 106–107, 203, 293, 335) in `docs/analysis/compatibility_with_pmdl.md` so all tables and sections accurately distinguish the historical pre-integration baseline from the implemented ISC v0.2.0 + PMDL v0.3.0 architecture per FR-014 (partial)
- [X] T045 Add a "Clear TTL Override" (`DELETE /api/v1/retention/projects/{project_id}/datasets/{dataset_id}/ttl`) action button on dataset rows in `src/dashboard/js/retention.js` with Playwright E2E coverage in `tests/e2e/pmdl_governance.spec.js` per FR-001 (partial)
