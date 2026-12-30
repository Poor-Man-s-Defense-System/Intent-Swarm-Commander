"""Hermetic FastAPI integration tests for /api/v1/retention/*, /api/v1/pipelines/*, and TTL-enforced AAR."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx
from jose import jwt
import pytest
from httpx import ASGITransport, AsyncClient

from src.uservice.base.pmdl_client import PmdlControlPlaneClient
from src.uservice.database.engine import get_db
from src.uservice.main import app
from src.uservice.security.jwt import JWT_ALGORITHM, JWT_ISSUER, JWT_SECRET


async def _dummy_db():
    yield None


def _auth_header(scopes: list[str], sub: str = "cmd-integration") -> dict[str, str]:
    now = datetime.now(timezone.utc)
    token = jwt.encode(
        {
            "sub": sub,
            "iss": JWT_ISSUER,
            "scope": " ".join(scopes),
            "iat": int(now.timestamp()),
            "exp": int((now + timedelta(hours=1)).timestamp()),
        },
        JWT_SECRET,
        algorithm=JWT_ALGORITHM,
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.mark.asyncio
async def test_retention_and_pipeline_routes_end_to_end():
    def pmdl_handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/ttl/summary"):
            return httpx.Response(
                200,
                json={
                    "project_id": "default-theater",
                    "default_policies": {"BRONZE": "30d"},
                    "counts": {"active": 1, "expiring_within_24h": 0, "held": 0, "soft_deleted": 0, "purged_tombstones": 0},
                    "datasets": [],
                    "query_artifacts_summary": {"active_caches": 0, "materialized_exports": 0, "query_history_logs": 0, "total_size_bytes": 0},
                },
            )
        if path.endswith("/datasets/swarm_telemetry/ttl") and request.method == "PUT":
            return httpx.Response(
                200,
                json={
                    "project_id": "default-theater",
                    "dataset_id": "swarm_telemetry",
                    "tier": "BRONZE",
                    "policy_source": "DATASET_EXPLICIT",
                    "effective_ttl_expression": "14d",
                    "effective_ttl_seconds": 1209600,
                    "granularity": "TIMESTAMP_COLUMN",
                    "timestamp_column": "timestamp",
                    "grace_period_expression": "24h",
                    "grace_period_seconds": 86400,
                    "retention_hold": False,
                    "lifecycle_status": "ACTIVE",
                },
            )
        if path.endswith("/ttl/cleanup") and request.method == "POST":
            return httpx.Response(
                200,
                json={
                    "run_id": "cleanup-1",
                    "trigger_type": "DRY_RUN",
                    "project_id": "default-theater",
                    "initiated_by": "cmd-integration",
                    "status": "SUCCESS",
                    "datasets_evaluated": 1,
                    "bytes_reclaimed": 4096,
                    "started_at": "2026-12-30T10:00:00Z",
                },
            )
        if path.endswith("/pipelines") and request.method == "POST":
            return httpx.Response(
                201,
                json={
                    "pipeline_id": "pl-99",
                    "project_id": "default-theater",
                    "name": "sensor_fusion",
                    "stage": "BRONZE_TO_SILVER",
                    "docker_image": "artemis-pipeline-runner:latest",
                    "default_cpu_limit": 2.0,
                    "default_memory_limit": "2g",
                },
            )
        if path.endswith("/pipelines/pl-99/run") and request.method == "POST":
            return httpx.Response(
                200,
                json={
                    "run_id": "run-99",
                    "project_id": "default-theater",
                    "pipeline_id": "pl-99",
                    "status": "FAILED",
                    "stage": "BRONZE_TO_SILVER",
                    "target_tier": "SILVER",
                    "target_dataset": "fused_targets",
                    "exit_code": 137,
                    "effective_cpu_limit": 2.0,
                    "effective_memory_limit": "128m",
                    "requested_memory_limit": "128m",
                    "resource_clamped": False,
                    "details": {
                        "oom_killed": True,
                        "error": "Out of Memory (OOM): Container killed (exit code 137) after exceeding effective memory limit of 128m.",
                    },
                },
            )
        return httpx.Response(404, json={"detail": f"Unhandled mock path {path}"})

    pmdl_client = PmdlControlPlaneClient(
        base_url="http://pmdl.test",
        transport=httpx.MockTransport(pmdl_handler),
    )
    app.state.pmdl_client = pmdl_client
    app.dependency_overrides[get_db] = _dummy_db

    headers = _auth_header(["retention:read", "retention:write", "pipeline:read", "pipeline:write"])
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            r_sum = await client.get("/api/v1/retention/projects/default-theater/summary", headers=headers)
            assert r_sum.status_code == 200
            assert r_sum.json()["data"]["project_id"] == "default-theater"

            r_ttl = await client.put(
                "/api/v1/retention/projects/default-theater/datasets/swarm_telemetry/ttl",
                headers=headers,
                json={
                    "tier": "BRONZE",
                    "ttl_expression": "14d",
                    "granularity": "TIMESTAMP_COLUMN",
                    "timestamp_column": "timestamp",
                },
            )
            assert r_ttl.status_code == 200
            assert r_ttl.json()["data"]["effective_ttl_expression"] == "14d"

            r_dry = await client.post(
                "/api/v1/retention/projects/default-theater/cleanup",
                headers=headers,
                json={"dry_run": True},
            )
            assert r_dry.status_code == 200
            assert r_dry.json()["data"]["trigger_type"] == "DRY_RUN"

            r_pl = await client.post(
                "/api/v1/pipelines/projects/default-theater",
                headers=headers,
                json={
                    "name": "sensor_fusion",
                    "stage": "BRONZE_TO_SILVER",
                    "script_content": "print('fuse')",
                    "default_cpu_limit": 2.0,
                    "default_memory_limit": "2g",
                },
            )
            assert r_pl.status_code == 201
            assert r_pl.json()["data"]["pipeline_id"] == "pl-99"

            r_run = await client.post(
                "/api/v1/pipelines/projects/default-theater/pl-99/run",
                headers=headers,
                json={"target_dataset": "fused_targets", "memory_limit": "128m"},
            )
            assert r_run.status_code == 200
            run_data = r_run.json()["data"]
            assert run_data["oom_killed"] is True
            assert run_data["exit_code"] == 137
            assert "128m" in run_data["oom_diagnostic"]
    finally:
        app.dependency_overrides.pop(get_db, None)
        await pmdl_client.close()


@pytest.mark.asyncio
async def test_pmdl_unreachable_returns_http_503_fail_fast():
    def down_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("PMDL down")

    pmdl_client = PmdlControlPlaneClient(
        base_url="http://pmdl.test",
        transport=httpx.MockTransport(down_handler),
    )
    app.state.pmdl_client = pmdl_client
    app.dependency_overrides[get_db] = _dummy_db
    headers = _auth_header(["retention:read", "pipeline:read"])
    try:
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            res = await client.get("/api/v1/retention/projects/default-theater/summary", headers=headers)
            assert res.status_code == 503
            assert res.json()["error"] == "pmdl_unavailable"

            res_pl = await client.get("/api/v1/pipelines/projects/default-theater", headers=headers)
            assert res_pl.status_code == 503
            assert res_pl.json()["error"] == "pmdl_unavailable"
    finally:
        app.dependency_overrides.pop(get_db, None)
        await pmdl_client.close()
