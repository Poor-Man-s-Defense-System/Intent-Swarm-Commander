"""Unified C2 REST API routes for PMDL v0.3.0 Pipeline Resource Governance."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.uservice.base.models.api.response import Response as ApiResponse
from src.uservice.base.pmdl_client import (
    PmdlControlPlaneClient,
    PmdlNotFoundError,
    PmdlPermissionError,
    PmdlValidationError,
)
from src.uservice.database.engine import get_db
from src.uservice.pipeline.facade.pipeline import PipelineFacade
from src.uservice.pipeline.models.contract.pipeline import (
    PipelineCreateRequest,
    PipelineResponse,
    PipelineRunAllocationResponse,
    PipelineRunTriggerRequest,
    PipelineUpdateRequest,
)
from src.uservice.security.middleware import require_scopes

router = APIRouter(prefix="/pipelines", tags=["Pipelines"])


def _get_pmdl_client(request: Request) -> PmdlControlPlaneClient:
    client = getattr(request.app.state, "pmdl_client", None)
    if client is None:
        client = PmdlControlPlaneClient()
        request.app.state.pmdl_client = client
    return client


def _translate_error(exc: Exception) -> HTTPException:
    if isinstance(exc, (PermissionError, PmdlPermissionError)):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, PmdlNotFoundError):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, (PmdlValidationError, ValueError)):
        return HTTPException(status_code=400, detail=str(exc))
    raise exc


@router.get("/projects/{project_id}")
async def list_pipelines(
    request: Request,
    project_id: str,
    user: dict = Depends(require_scopes(["pipeline:read"])),
    session: AsyncSession = Depends(get_db),
):
    facade = await PipelineFacade.create(
        session=session, user=user, pmdl_client=_get_pmdl_client(request)
    )
    try:
        data = await facade.list_pipelines(project_id)
    except (PermissionError, PmdlPermissionError, PmdlNotFoundError, PmdlValidationError, ValueError) as exc:
        raise _translate_error(exc) from exc
    return ApiResponse[list[PipelineResponse]].create(data=data)


@router.post("/projects/{project_id}", status_code=status.HTTP_201_CREATED)
async def create_pipeline(
    request: Request,
    project_id: str,
    body: PipelineCreateRequest,
    user: dict = Depends(require_scopes(["pipeline:write"])),
    session: AsyncSession = Depends(get_db),
):
    facade = await PipelineFacade.create(
        session=session, user=user, pmdl_client=_get_pmdl_client(request)
    )
    try:
        data = await facade.create_pipeline(project_id, body)
    except (PermissionError, PmdlPermissionError, PmdlNotFoundError, PmdlValidationError, ValueError) as exc:
        raise _translate_error(exc) from exc
    return ApiResponse[PipelineResponse].create(data=data)


@router.put("/projects/{project_id}/{pipeline_id}")
async def update_pipeline(
    request: Request,
    project_id: str,
    pipeline_id: str,
    body: PipelineUpdateRequest,
    user: dict = Depends(require_scopes(["pipeline:write"])),
    session: AsyncSession = Depends(get_db),
):
    facade = await PipelineFacade.create(
        session=session, user=user, pmdl_client=_get_pmdl_client(request)
    )
    try:
        data = await facade.update_pipeline(project_id, pipeline_id, body)
    except (PermissionError, PmdlPermissionError, PmdlNotFoundError, PmdlValidationError, ValueError) as exc:
        raise _translate_error(exc) from exc
    return ApiResponse[PipelineResponse].create(data=data)


@router.post("/projects/{project_id}/{pipeline_id}/run")
async def trigger_pipeline_run(
    request: Request,
    project_id: str,
    pipeline_id: str,
    body: PipelineRunTriggerRequest,
    user: dict = Depends(require_scopes(["pipeline:write"])),
    session: AsyncSession = Depends(get_db),
):
    facade = await PipelineFacade.create(
        session=session, user=user, pmdl_client=_get_pmdl_client(request)
    )
    try:
        data = await facade.trigger_pipeline_run(project_id, pipeline_id, body)
    except (PermissionError, PmdlPermissionError, PmdlNotFoundError, PmdlValidationError, ValueError) as exc:
        raise _translate_error(exc) from exc
    return ApiResponse[PipelineRunAllocationResponse].create(data=data)


@router.get("/projects/{project_id}/{pipeline_id}/runs")
async def list_pipeline_runs(
    request: Request,
    project_id: str,
    pipeline_id: str,
    user: dict = Depends(require_scopes(["pipeline:read"])),
    session: AsyncSession = Depends(get_db),
):
    facade = await PipelineFacade.create(
        session=session, user=user, pmdl_client=_get_pmdl_client(request)
    )
    try:
        data = await facade.list_pipeline_runs(project_id, pipeline_id)
    except (PermissionError, PmdlPermissionError, PmdlNotFoundError, PmdlValidationError, ValueError) as exc:
        raise _translate_error(exc) from exc
    return ApiResponse[list[PipelineRunAllocationResponse]].create(data=data)
