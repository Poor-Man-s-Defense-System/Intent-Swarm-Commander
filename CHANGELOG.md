# Changelog

All notable changes to **Intent-Swarm-Commander** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.3.0] - 2026-12-30

### Added
- **PMDL v0.3.0 Hybrid Control/Data Plane Integration (`014-pmdl-feature-integration`)**:
  - Co-located `pmdl_api` (`:8001`, `1536m`, `/health` check), `pmdl_postgres` (`:5433`, `512m`), and `pmdl_redis` (`:6379`, `256m`) in `docker-compose.yml` on `c2-shared-net`.
  - Shared single-path async control-plane client (`src/uservice/base/pmdl_client.py`) with strict fail-fast HTTP `503` (`PmdlUnavailableError`) handling.
  - **Retention & TTL Domain** (`src/uservice/retention/`, `/api/v1/retention/*`, scopes `retention:read` / `retention:write`): per-dataset TTL CRUD, theater/tier/query-data defaults, idempotent `30d` `TIMESTAMP_COLUMN` auto-configuration for `swarm_telemetry`, dataset & theater-wide Retention Holds, two-stage `SOFT_DELETED` restoration (`409 Conflict` on `PURGED`), dry-run/live cleanup triggers, and immutable cleanup audit history.
  - **Read-Time TTL Enforcement**: wired `RetentionFacade.resolve_read_cutoff` across `AnalyticsFacade.run_aar`, `SmeacFacade` / `SmeacCopilot`, and `ThreatFacade` (`list_targets`, `get_target_lineage`) with strict fail-fast `503` when PMDL is unreachable.
  - **Pipeline Resource Limits Domain** (`src/uservice/pipeline/`, `/api/v1/pipelines/*`, scopes `pipeline:read` / `pipeline:write`): pipeline CRUD with optional default CPU/memory limits, per-run CPU/memory overrides, minimum operational floor validation (`>= 0.1` CPU, `>= 64m` RAM), `reject`/`clamp` overflow handling, and explicit Out-of-Memory (`exit_code: 137`) diagnostic hydration.
  - **Tactical Dashboard Governance UI**: added **PMDL Retention & TTL Governance** (`src/dashboard/js/retention.js`) and **PMDL Pipelines & Resource Limits** (`src/dashboard/js/pipelines.js`) panels to `src/dashboard/index.html`.
  - **Hermetic Test Suite**: added contract (`tests/contract/test_pmdl_v03_contracts.py`), unit (`tests/unit/test_retention_facade.py`, `tests/unit/test_pipeline_facade.py`), integration (`tests/integration/test_pmdl_retention_pipeline.py`), and Playwright E2E (`tests/e2e/pmdl_governance.spec.js`) tests.

### Changed
- Reconciled `docs/analysis/compatibility_with_pmdl.md`, `docs/system_architecture.md`, `docs/deployment.md`, `docs/README.md`, and root `README.md` to ISC `v0.3.0` + PMDL `v0.3.0`.
- Added `/api/v1/retention` and `/api/v1/pipelines` to `_DIRECT_PREFIXES` in `src/uservice/security/proxy.py` and issued `retention:read/write` and `pipeline:read/write` scopes on commander login.
- Bumped project version from `0.2.0` to `0.3.0` across `VERSION`, `pyproject.toml`, `src/uservice/main.py`, and `src/dashboard/index.html`.

### Removed
- Deleted deprecated `docs/Intent-Swarm-Commander-Architecture.pdf` and removed all references to it from `docs/README.md`.

## [0.2.0] - 2026-12-04

### Added
- Mission Replay UI and Ed25519-signed AAR Audit Bundle export (`013-aar-replay-ui`).
- Gradual corridor path discovery and adaptive survey (`012-corridor-path-discovery`).
- Edge-autonomous obstacle avoidance (`011-edge-obstacle-avoidance`).
- Headless SITL flight, fly-and-detect, and multi-drone vision HITL (`008`–`010`).
- Initial PMDL C4ISR stack integration (MQTT, MinIO Parquet, DuckDB AAR, Memgraph threats) and single-path production enforcement (`005`–`007`).
