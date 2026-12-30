"""Unified C2 REST API routes for PMDL v0.2.0 Retention & TTL Governance."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from src.uservice.base.models.api.response import Response as ApiResponse
from src.uservice.base.pmdl_client import (
    PmdlConflictError,
    PmdlControlPlaneClient,
    PmdlNotFoundError,
    PmdlPermissionError,
    PmdlValidationError,
)
from src.uservice.database.engine import get_db
from src.uservice.retention.facade.retention import RetentionFacade
from src.uservice.retention.models.contract.retention import (
    CleanupAuditRecord,
    CleanupTriggerRequest,
    DatasetRestoreRequest,
    DatasetRetentionState,
    DatasetTTLSetRequest,
    ProjectRetentionSummary,
    ProjectTTLDefaultsRequest,
    RetentionHoldRequest,
    StorageTier,
)
from src.uservice.security.middleware import require_scopes

router = APIRouter(prefix="/retention", tags=["Retention"])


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
    if isinstance(exc, PmdlConflictError):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, (PmdlValidationError, ValueError)):
        return HTTPException(status_code=400, detail=str(exc))
    raise exc


@router.get("/projects/{project_id}/summary")
async def get_retention_summary(
    request: Request,
    project_id: str,
    user: dict = Depends(require_scopes(["retention:read"])),
    session: AsyncSession = Depends(get_db),
):
    facade = await RetentionFacade.create(
        session=session, user=user, pmdl_client=_get_pmdl_client(request)
    )
    try:
        data = await facade.get_summary(project_id)
    except (PermissionError, PmdlPermissionError, PmdlNotFoundError, PmdlValidationError, ValueError) as exc:
        raise _translate_error(exc) from exc
    return ApiResponse[ProjectRetentionSummary].create(data=data)


@router.get("/projects/{project_id}/datasets/{dataset_id}/ttl")
async def get_dataset_ttl(
    request: Request,
    project_id: str,
    dataset_id: str,
    tier: StorageTier = Query(default="BRONZE"),
    user: dict = Depends(require_scopes(["retention:read"])),
    session: AsyncSession = Depends(get_db),
):
    facade = await RetentionFacade.create(
        session=session, user=user, pmdl_client=_get_pmdl_client(request)
    )
    try:
        data = await facade.get_dataset_ttl(project_id, dataset_id, tier=tier)
    except (PermissionError, PmdlPermissionError, PmdlNotFoundError, PmdlValidationError, ValueError) as exc:
        raise _translate_error(exc) from exc
    return ApiResponse[DatasetRetentionState].create(data=data)


@router.put("/projects/{project_id}/datasets/{dataset_id}/ttl")
async def set_dataset_ttl(
    request: Request,
    project_id: str,
    dataset_id: str,
    body: DatasetTTLSetRequest,
    user: dict = Depends(require_scopes(["retention:write"])),
    session: AsyncSession = Depends(get_db),
):
    facade = await RetentionFacade.create(
        session=session, user=user, pmdl_client=_get_pmdl_client(request)
    )
    try:
        data = await facade.set_dataset_ttl(project_id, dataset_id, body)
    except (PermissionError, PmdlPermissionError, PmdlNotFoundError, PmdlValidationError, ValueError) as exc:
        raise _translate_error(exc) from exc
    return ApiResponse[DatasetRetentionState].create(data=data)


@router.delete("/projects/{project_id}/datasets/{dataset_id}/ttl")
async def clear_dataset_ttl(
    request: Request,
    project_id: str,
    dataset_id: str,
    tier: StorageTier = Query(default="BRONZE"),
    user: dict = Depends(require_scopes(["retention:write"])),
    session: AsyncSession = Depends(get_db),
):
    facade = await RetentionFacade.create(
        session=session, user=user, pmdl_client=_get_pmdl_client(request)
    )
    try:
        data = await facade.clear_dataset_ttl(project_id, dataset_id, tier=tier)
    except (PermissionError, PmdlPermissionError, PmdlNotFoundError, PmdlValidationError, ValueError) as exc:
        raise _translate_error(exc) from exc
    return ApiResponse[DatasetRetentionState].create(data=data)


@router.put("/projects/{project_id}/defaults")
async def set_project_ttl_defaults(
    request: Request,
    project_id: str,
    body: ProjectTTLDefaultsRequest,
    user: dict = Depends(require_scopes(["retention:write"])),
    session: AsyncSession = Depends(get_db),
):
    facade = await RetentionFacade.create(
        session=session, user=user, pmdl_client=_get_pmdl_client(request)
    )
    try:
        data = await facade.set_project_defaults(project_id, body)
    except (PermissionError, PmdlPermissionError, PmdlNotFoundError, PmdlValidationError, ValueError) as exc:
        raise _translate_error(exc) from exc
    return ApiResponse[dict[str, Any]].create(data=data)


@router.put("/projects/{project_id}/datasets/{dataset_id}/hold")
async def set_dataset_hold(
    request: Request,
    project_id: str,
    dataset_id: str,
    body: RetentionHoldRequest,
    user: dict = Depends(require_scopes(["retention:write"])),
    session: AsyncSession = Depends(get_db),
):
    facade = await RetentionFacade.create(
        session=session, user=user, pmdl_client=_get_pmdl_client(request)
    )
    try:
        data = await facade.set_dataset_hold(project_id, dataset_id, body)
    except (PermissionError, PmdlPermissionError, PmdlNotFoundError, PmdlValidationError, ValueError) as exc:
        raise _translate_error(exc) from exc
    return ApiResponse[DatasetRetentionState].create(data=data)


@router.put("/projects/{project_id}/hold")
async def set_project_hold(
    request: Request,
    project_id: str,
    body: RetentionHoldRequest,
    user: dict = Depends(require_scopes(["retention:write"])),
    session: AsyncSession = Depends(get_db),
):
    facade = await RetentionFacade.create(
        session=session, user=user, pmdl_client=_get_pmdl_client(request)
    )
    try:
        data = await facade.set_project_hold(project_id, body)
    except (PermissionError, PmdlPermissionError, PmdlNotFoundError, PmdlValidationError, ValueError) as exc:
        raise _translate_error(exc) from exc
    return ApiResponse[dict[str, Any]].create(data=data)


@router.post("/projects/{project_id}/datasets/{dataset_id}/restore")
async def restore_dataset(
    request: Request,
    project_id: str,
    dataset_id: str,
    body: DatasetRestoreRequest,
    user: dict = Depends(require_scopes(["retention:write"])),
    session: AsyncSession = Depends(get_db),
):
    facade = await RetentionFacade.create(
        session=session, user=user, pmdl_client=_get_pmdl_client(request)
    )
    try:
        data = await facade.restore_dataset(project_id, dataset_id, body)
    except (
        PermissionError,
        PmdlPermissionError,
        PmdlNotFoundError,
        PmdlConflictError,
        PmdlValidationError,
        ValueError,
    ) as exc:
        raise _translate_error(exc) from exc
    return ApiResponse[DatasetRetentionState].create(data=data)


@router.post("/projects/{project_id}/cleanup")
async def trigger_cleanup(
    request: Request,
    project_id: str,
    body: CleanupTriggerRequest,
    user: dict = Depends(require_scopes(["retention:read"])),
    session: AsyncSession = Depends(get_db),
):
    facade = await RetentionFacade.create(
        session=session, user=user, pmdl_client=_get_pmdl_client(request)
    )
    try:
        data = await facade.trigger_cleanup(project_id, body)
    except (PermissionError, PmdlPermissionError, PmdlNotFoundError, PmdlValidationError, ValueError) as exc:
        raise _translate_error(exc) from exc
    return ApiResponse[CleanupAuditRecord].create(data=data)


@router.get("/projects/{project_id}/cleanup/runs")
async def list_cleanup_runs(
    request: Request,
    project_id: str,
    limit: int = Query(default=20, ge=1, le=200),
    user: dict = Depends(require_scopes(["retention:read"])),
    session: AsyncSession = Depends(get_db),
):
    facade = await RetentionFacade.create(
        session=session, user=user, pmdl_client=_get_pmdl_client(request)
    )
    try:
        data = await facade.list_cleanup_runs(project_id, limit=limit)
    except (PermissionError, PmdlPermissionError, PmdlNotFoundError, PmdlValidationError, ValueError) as exc:
        raise _translate_error(exc) from exc
    return ApiResponse[list[CleanupAuditRecord]].create(data=data)
