# Quickstart & Validation Guide: PMDL v0.3 Feature Integration

**Feature**: `014-pmdl-feature-integration`  
**Date**: 2026-12-30  
**Contracts**: [contracts/isc_pmdl_api_contracts.md](contracts/isc_pmdl_api_contracts.md) | **Data Model**: [data-model.md](data-model.md)

## Prerequisites

- Docker & Docker Compose v2.20+
- Python 3.11+ with ISC `.venv` installed (`pytest`, `httpx`, `respx`)
- Node.js 18+ with Playwright installed (for dashboard E2E tests)
- Sibling PMDL v0.3.0 repository or built `pmdl-platform:0.3.0` image available locally

## 1. Hermetic Automated Validation (No External Network Required)

Run the contract, unit, and integration test suites (all PMDL control-plane HTTP calls are stubbed deterministically with `respx` inside `tests/`):

```bash
pytest tests/contract/test_pmdl_v03_contracts.py \
       tests/unit/test_retention_facade.py \
       tests/unit/test_pipeline_facade.py \
       tests/integration/test_pmdl_retention_pipeline.py
```

**Expected Outcome**:
- All contract validations match PMDL v0.2.0 (`009`) and v0.3.0 (`010`) schemas.
- Over-cap requests (`cpu_limit: 8.0` or `memory_limit: "8g"`) return `400` under `reject` policy and return `resource_clamped: true` under `clamp` policy.
- OOM runs (`exit_code: 137`) surface `status: "FAILED"`, `oom_killed: true`, and explicit `oom_diagnostic` citing the applied memory limit.
- Unreachable PMDL returns HTTP `503` (`pmdl_unavailable`) across retention, pipeline, and AAR endpoints (zero silent fallbacks).
- Expired or `SOFT_DELETED` datasets return zero expired telemetry rows in `/api/v1/analytics/aar`.

## 2. Dashboard UI Validation (Playwright)

```bash
npx playwright test tests/e2e/pmdl_governance.spec.js
```

**Expected Outcome**:
- Retention panel displays theater summary counts, allows editing dataset TTL, toggling Retention Hold with reason, restoring a `SOFT_DELETED` dataset, previewing a dry-run cleanup, and viewing audit history.
- Pipelines panel displays per-pipeline CPU/memory defaults, allows triggering a run with custom overrides, highlights `CLAMPED` badges, and displays OOM diagnostic banners for failed exit-137 runs.

## 3. Co-Located Stack Smoke Verification

1. Start the unified stack (including `pmdl_api`, `pmdl_postgres`, `pmdl_redis`, and `isc_backend`):
   ```bash
   docker compose up -d
   ```
2. Verify PMDL and ISC health:
   ```bash
   curl -s http://localhost:8001/health
   curl -s http://localhost:8000/health
   ```
3. Verify swarm telemetry auto-initialized with event-timestamp TTL (`30d`, `TIMESTAMP_COLUMN`, `timestamp`):
   ```bash
   curl -s -H "Authorization: Bearer $TOKEN" \
     "http://localhost:8000/api/v1/retention/projects/default-theater/datasets/swarm_telemetry/ttl?tier=BRONZE"
   ```
4. Preview cleanup dry-run and inspect audit history:
   ```bash
   curl -s -X POST -H "Authorization: Bearer $TOKEN" \
     -H "Content-Type: application/json" \
     -d '{"dry_run": true, "include_query_artifacts": true}' \
     "http://localhost:8000/api/v1/retention/projects/default-theater/cleanup"
   ```

## 4. Documentation & Hygiene Verification

- Confirm `docs/Intent-Swarm-Commander-Architecture.pdf` is deleted and zero references remain in `docs/README.md` or other guides:
  ```bash
  test ! -f docs/Intent-Swarm-Commander-Architecture.pdf
  grep -rn "Intent-Swarm-Commander-Architecture.pdf" docs/ || echo "Clean: no stale PDF links"
  ```
- Confirm `docs/analysis/compatibility_with_pmdl.md`, `docs/system_architecture.md`, `docs/deployment.md`, and `docs/README.md` reflect ISC `v0.2.0` + PMDL `v0.3.0`.
- After any Docker image rebuild during implementation, remove superseded/dangling images per Constitution Principle VIII (`docker image prune -f`).
