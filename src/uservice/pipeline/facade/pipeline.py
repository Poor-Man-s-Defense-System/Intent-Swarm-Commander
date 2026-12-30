"""Pipeline Domain Facade — PMDL v0.3.0 Resource-Bounded Tactical Data Pipelines."""

from __future__ import annotations

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from src.uservice.base.facade.base import DomainFacade
from src.uservice.base.pmdl_client import PmdlControlPlaneClient
from src.uservice.pipeline.models.contract.pipeline import (
    PipelineCreateRequest,
    PipelineResponse,
    PipelineRunAllocationResponse,
    PipelineRunTriggerRequest,
    PipelineUpdateRequest,
)
from src.uservice.pipeline.operations.pmdl_pipeline import PmdlPipelineOperations


class PipelineFacade(DomainFacade):
    """Unified C2 facade orchestrating PMDL v0.3.0 pipelines and resource limits."""

    def __init__(
        self,
        session: AsyncSession | None,
        user: dict[str, Any],
        pmdl_client: PmdlControlPlaneClient,
    ) -> None:
        super().__init__(session=session, user=user)  # type: ignore[arg-type]
        self.pmdl_client = pmdl_client
        self.ops = PmdlPipelineOperations(pmdl_client)

    @classmethod
    async def create(
        cls,
        session: AsyncSession | None,
        user: dict[str, Any],
        pmdl_client: PmdlControlPlaneClient,
    ) -> "PipelineFacade":
        return cls(session=session, user=user, pmdl_client=pmdl_client)

    @property
    def _actor_id(self) -> str:
        return str(self.user.get("sub") or "commander")

    async def list_pipelines(self, project_id: str) -> list[PipelineResponse]:
        self.require_scope("pipeline:read")
        self.assert_project_access(project_id)
        return await self.ops.list_pipelines(project_id, actor_id=self._actor_id)

    async def create_pipeline(
        self,
        project_id: str,
        body: PipelineCreateRequest,
    ) -> PipelineResponse:
        self.require_scope("pipeline:write")
        self.assert_project_access(project_id)
        return await self.ops.create_pipeline(project_id, body, actor_id=self._actor_id)

    async def update_pipeline(
        self,
        project_id: str,
        pipeline_id: str,
        body: PipelineUpdateRequest,
    ) -> PipelineResponse:
        self.require_scope("pipeline:write")
        self.assert_project_access(project_id)
        return await self.ops.update_pipeline(project_id, pipeline_id, body, actor_id=self._actor_id)

    async def trigger_pipeline_run(
        self,
        project_id: str,
        pipeline_id: str,
        body: PipelineRunTriggerRequest,
    ) -> PipelineRunAllocationResponse:
        self.require_scope("pipeline:write")
        self.assert_project_access(project_id)
        return await self.ops.trigger_pipeline_run(
            project_id, pipeline_id, body, actor_id=self._actor_id
        )

    async def list_pipeline_runs(
        self,
        project_id: str,
        pipeline_id: str,
    ) -> list[PipelineRunAllocationResponse]:
        self.require_scope("pipeline:read")
        self.assert_project_access(project_id)
        return await self.ops.list_pipeline_runs(project_id, pipeline_id, actor_id=self._actor_id)
