"""Hermetic unit tests for PipelineFacade (PMDL v0.3.0 resource limits & OOM diagnostics)."""

from __future__ import annotations

import httpx
import pytest

from src.uservice.base.pmdl_client import (
    PmdlControlPlaneClient,
    PmdlUnavailableError,
    PmdlValidationError,
)
from src.uservice.pipeline.facade.pipeline import PipelineFacade
from src.uservice.pipeline.models.contract.pipeline import (
    PipelineCreateRequest,
    PipelineRunTriggerRequest,
)


def _make_client(handler) -> PmdlControlPlaneClient:
    return PmdlControlPlaneClient(
        base_url="http://pmdl.test",
        api_token="test-token",
        transport=httpx.MockTransport(handler),
    )


@pytest.mark.asyncio
async def test_pipeline_create_clamped_run_and_oom_hydration():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST" and request.url.path.endswith("/pipelines"):
            return httpx.Response(
                201,
                json={
                    "pipeline_id": "pl-1",
                    "project_id": "default-theater",
                    "name": "cleanse_telemetry",
                    "stage": "BRONZE_TO_SILVER",
                    "docker_image": "artemis-pipeline-runner:latest",
                    "default_cpu_limit": 1.5,
                    "default_memory_limit": "1g",
                },
            )
        if request.method == "POST" and request.url.path.endswith("/pl-1/run"):
            body = request.content.decode()
            if "6g" in body:
                return httpx.Response(
                    200,
                    json={
                        "run_id": "run-clamped",
                        "project_id": "default-theater",
                        "pipeline_id": "pl-1",
                        "status": "SUCCESS",
                        "stage": "BRONZE_TO_SILVER",
                        "target_tier": "SILVER",
                        "target_dataset": "clean_logs",
                        "exit_code": 0,
                        "effective_cpu_limit": 4.0,
                        "effective_memory_limit": "4g",
                        "requested_cpu_limit": 6.0,
                        "requested_memory_limit": "6g",
                        "resource_clamped": True,
                        "details": {"cpu_source": "run_override", "memory_source": "run_override"},
                    },
                )
            return httpx.Response(
                200,
                json={
                    "run_id": "run-oom",
                    "project_id": "default-theater",
                    "pipeline_id": "pl-1",
                    "status": "FAILED",
                    "stage": "BRONZE_TO_SILVER",
                    "target_tier": "SILVER",
                    "target_dataset": "clean_logs",
                    "exit_code": 137,
                    "logs": "Out of Memory (OOM): Container killed (exit code 137) after exceeding effective memory limit of 128m.",
                    "effective_cpu_limit": 1.5,
                    "effective_memory_limit": "128m",
                    "requested_memory_limit": "128m",
                    "resource_clamped": False,
                    "details": {"oom_killed": True, "memory_source": "run_override"},
                },
            )
        return httpx.Response(404)

    client = _make_client(handler)
    facade = PipelineFacade(
        session=None,
        user={"sub": "cmd-1", "scope": "pipeline:read pipeline:write"},
        pmdl_client=client,
    )
    created = await facade.create_pipeline(
        "default-theater",
        PipelineCreateRequest(
            name="cleanse_telemetry",
            script_content="print('ok')",
            default_cpu_limit=1.5,
            default_memory_limit="1g",
        ),
    )
    assert created.pipeline_id == "pl-1"

    clamped = await facade.trigger_pipeline_run(
        "default-theater",
        "pl-1",
        PipelineRunTriggerRequest(target_dataset="clean_logs", cpu_limit=6.0, memory_limit="6g"),
    )
    assert clamped.resource_clamped is True
    assert clamped.effective_cpu_limit == 4.0
    assert clamped.effective_memory_limit == "4g"

    oom = await facade.trigger_pipeline_run(
        "default-theater",
        "pl-1",
        PipelineRunTriggerRequest(target_dataset="clean_logs", memory_limit="128m"),
    )
    assert oom.status == "FAILED"
    assert oom.exit_code == 137
    assert oom.oom_killed is True
    assert "128m" in (oom.oom_diagnostic or "")
    await client.close()


@pytest.mark.asyncio
async def test_pipeline_reject_over_cap_rbac_and_fail_fast():
    def reject_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400,
            json={"detail": "Requested CPU limit 8.0 cores exceeds administrator hard maximum cap of 4.0 cores."},
        )

    client = _make_client(reject_handler)
    writer = PipelineFacade(
        session=None,
        user={"sub": "cmd-1", "scope": "pipeline:read pipeline:write"},
        pmdl_client=client,
    )
    with pytest.raises(PmdlValidationError, match="hard maximum cap"):
        await writer.trigger_pipeline_run(
            "default-theater",
            "pl-1",
            PipelineRunTriggerRequest(target_dataset="clean_logs", cpu_limit=8.0),
        )

    reader = PipelineFacade(
        session=None,
        user={"sub": "analyst-1", "scope": "pipeline:read"},
        pmdl_client=client,
    )
    with pytest.raises(PermissionError):
        await reader.create_pipeline(
            "default-theater",
            PipelineCreateRequest(name="p1", script_content="print(1)"),
        )
    await client.close()

    def down_handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("pmdl down")

    down_client = _make_client(down_handler)
    down_facade = PipelineFacade(
        session=None,
        user={"sub": "cmd-1", "scope": "pipeline:read"},
        pmdl_client=down_client,
    )
    with pytest.raises(PmdlUnavailableError):
        await down_facade.list_pipelines("default-theater")
    await down_client.close()
