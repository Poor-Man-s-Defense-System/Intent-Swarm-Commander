"""PMDL v0.3.0 pipeline resource-limit control-plane HTTP adapter operations."""

from __future__ import annotations

from typing import Any

from src.uservice.base.pmdl_client import PmdlControlPlaneClient, validate_safe_identifier
from src.uservice.pipeline.models.contract.pipeline import (
    PipelineCreateRequest,
    PipelineResponse,
    PipelineRunAllocationResponse,
    PipelineRunTriggerRequest,
    PipelineUpdateRequest,
)


def _hydrate_run_response(raw: dict[str, Any]) -> PipelineRunAllocationResponse:
    details = raw.get("details") if isinstance(raw.get("details"), dict) else {}
    exit_code = raw.get("exit_code")
    oom_killed = bool(details.get("oom_killed")) or exit_code == 137
    oom_diagnostic: str | None = None
    if oom_killed:
        oom_diagnostic = (
            str(details.get("error") or "").strip()
            or str(raw.get("logs") or "").strip()
            or (
                f"Out of Memory (OOM): Container killed (exit code 137) after exceeding "
                f"effective memory limit of {raw.get('effective_memory_limit')}."
            )
        )
    hydrated = {
        **raw,
        "oom_killed": oom_killed,
        "oom_diagnostic": oom_diagnostic,
        "cpu_source": raw.get("cpu_source") or details.get("cpu_source"),
        "memory_source": raw.get("memory_source") or details.get("memory_source"),
    }
    return PipelineRunAllocationResponse.model_validate(hydrated)


class PmdlPipelineOperations:
    """Thin, single-path adapter calling PMDL's /api/v1/projects/{id}/pipelines routes."""

    def __init__(self, client: PmdlControlPlaneClient) -> None:
        self.client = client

    async def list_pipelines(self, project_id: str, *, actor_id: str | None = None) -> list[PipelineResponse]:
        pid = validate_safe_identifier(project_id, "project_id")
        data = await self.client.request("GET", f"/api/v1/projects/{pid}/pipelines", actor_id=actor_id)
        items = data if isinstance(data, list) else []
        return [PipelineResponse.model_validate(item) for item in items]

    async def create_pipeline(
        self,
        project_id: str,
        body: PipelineCreateRequest,
        *,
        actor_id: str | None = None,
    ) -> PipelineResponse:
        pid = validate_safe_identifier(project_id, "project_id")
        data = await self.client.request(
            "POST",
            f"/api/v1/projects/{pid}/pipelines",
            json_body=body.model_dump(mode="json", exclude_none=True),
            actor_id=actor_id,
        )
        return PipelineResponse.model_validate(data)

    async def update_pipeline(
        self,
        project_id: str,
        pipeline_id: str,
        body: PipelineUpdateRequest,
        *,
        actor_id: str | None = None,
    ) -> PipelineResponse:
        pid = validate_safe_identifier(project_id, "project_id")
        plid = validate_safe_identifier(pipeline_id, "pipeline_id")
        data = await self.client.request(
            "PUT",
            f"/api/v1/projects/{pid}/pipelines/{plid}",
            json_body=body.model_dump(mode="json", exclude_none=True),
            actor_id=actor_id,
        )
        return PipelineResponse.model_validate(data)

    async def trigger_pipeline_run(
        self,
        project_id: str,
        pipeline_id: str,
        body: PipelineRunTriggerRequest,
        *,
        actor_id: str | None = None,
    ) -> PipelineRunAllocationResponse:
        pid = validate_safe_identifier(project_id, "project_id")
        plid = validate_safe_identifier(pipeline_id, "pipeline_id")
        data = await self.client.request(
            "POST",
            f"/api/v1/projects/{pid}/pipelines/{plid}/run",
            json_body=body.model_dump(mode="json", exclude_none=True),
            actor_id=actor_id,
        )
        return _hydrate_run_response(data)

    async def list_pipeline_runs(
        self,
        project_id: str,
        pipeline_id: str,
        *,
        actor_id: str | None = None,
    ) -> list[PipelineRunAllocationResponse]:
        pid = validate_safe_identifier(project_id, "project_id")
        plid = validate_safe_identifier(pipeline_id, "pipeline_id")
        data = await self.client.request(
            "GET",
            f"/api/v1/projects/{pid}/pipelines/{plid}/runs",
            actor_id=actor_id,
        )
        items = data if isinstance(data, list) else []
        return [_hydrate_run_response(item) for item in items]
