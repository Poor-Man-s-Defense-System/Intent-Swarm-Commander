"""PMDL v0.2.0 retention control-plane HTTP adapter operations."""

from __future__ import annotations

from typing import Any

from src.uservice.base.pmdl_client import PmdlControlPlaneClient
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
    validate_safe_identifier,
)


class PmdlRetentionOperations:
    """Thin, single-path adapter calling PMDL's /api/v1/projects/{id}/... retention routes."""

    def __init__(self, client: PmdlControlPlaneClient) -> None:
        self.client = client

    async def get_summary(self, project_id: str, *, actor_id: str | None = None) -> ProjectRetentionSummary:
        pid = validate_safe_identifier(project_id, "project_id")
        data = await self.client.request("GET", f"/api/v1/projects/{pid}/ttl/summary", actor_id=actor_id)
        return ProjectRetentionSummary.model_validate(data)

    async def get_dataset_ttl(
        self,
        project_id: str,
        dataset_id: str,
        *,
        tier: StorageTier = "BRONZE",
        actor_id: str | None = None,
    ) -> DatasetRetentionState:
        pid = validate_safe_identifier(project_id, "project_id")
        did = validate_safe_identifier(dataset_id, "dataset_id")
        data = await self.client.request(
            "GET",
            f"/api/v1/projects/{pid}/datasets/{did}/ttl",
            params={"tier": tier},
            actor_id=actor_id,
        )
        return DatasetRetentionState.model_validate(data)

    async def set_dataset_ttl(
        self,
        project_id: str,
        dataset_id: str,
        body: DatasetTTLSetRequest,
        *,
        actor_id: str | None = None,
    ) -> DatasetRetentionState:
        pid = validate_safe_identifier(project_id, "project_id")
        did = validate_safe_identifier(dataset_id, "dataset_id")
        data = await self.client.request(
            "PUT",
            f"/api/v1/projects/{pid}/datasets/{did}/ttl",
            json_body=body.model_dump(mode="json"),
            actor_id=actor_id,
        )
        return DatasetRetentionState.model_validate(data)

    async def clear_dataset_ttl(
        self,
        project_id: str,
        dataset_id: str,
        *,
        tier: StorageTier = "BRONZE",
        actor_id: str | None = None,
    ) -> DatasetRetentionState:
        pid = validate_safe_identifier(project_id, "project_id")
        did = validate_safe_identifier(dataset_id, "dataset_id")
        data = await self.client.request(
            "DELETE",
            f"/api/v1/projects/{pid}/datasets/{did}/ttl",
            params={"tier": tier},
            actor_id=actor_id,
        )
        return DatasetRetentionState.model_validate(data)

    async def set_project_defaults(
        self,
        project_id: str,
        body: ProjectTTLDefaultsRequest,
        *,
        actor_id: str | None = None,
    ) -> dict[str, Any]:
        pid = validate_safe_identifier(project_id, "project_id")
        data = await self.client.request(
            "PUT",
            f"/api/v1/projects/{pid}/ttl/defaults",
            json_body=body.model_dump(mode="json"),
            actor_id=actor_id,
        )
        return data if isinstance(data, dict) else {"policy": data}

    async def set_dataset_hold(
        self,
        project_id: str,
        dataset_id: str,
        body: RetentionHoldRequest,
        *,
        actor_id: str | None = None,
    ) -> DatasetRetentionState:
        pid = validate_safe_identifier(project_id, "project_id")
        did = validate_safe_identifier(dataset_id, "dataset_id")
        data = await self.client.request(
            "PUT",
            f"/api/v1/projects/{pid}/datasets/{did}/hold",
            json_body=body.model_dump(mode="json"),
            actor_id=actor_id,
        )
        return DatasetRetentionState.model_validate(data)

    async def set_project_hold(
        self,
        project_id: str,
        body: RetentionHoldRequest,
        *,
        actor_id: str | None = None,
    ) -> dict[str, Any]:
        pid = validate_safe_identifier(project_id, "project_id")
        data = await self.client.request(
            "PUT",
            f"/api/v1/projects/{pid}/ttl/hold",
            json_body=body.model_dump(mode="json"),
            actor_id=actor_id,
        )
        return data if isinstance(data, dict) else {"result": data}

    async def restore_dataset(
        self,
        project_id: str,
        dataset_id: str,
        body: DatasetRestoreRequest,
        *,
        actor_id: str | None = None,
    ) -> DatasetRetentionState:
        pid = validate_safe_identifier(project_id, "project_id")
        did = validate_safe_identifier(dataset_id, "dataset_id")
        data = await self.client.request(
            "POST",
            f"/api/v1/projects/{pid}/datasets/{did}/ttl/restore",
            json_body=body.model_dump(mode="json"),
            actor_id=actor_id,
        )
        return DatasetRetentionState.model_validate(data)

    async def trigger_cleanup(
        self,
        project_id: str,
        body: CleanupTriggerRequest,
        *,
        actor_id: str | None = None,
    ) -> CleanupAuditRecord:
        pid = validate_safe_identifier(project_id, "project_id")
        data = await self.client.request(
            "POST",
            f"/api/v1/projects/{pid}/ttl/cleanup",
            json_body=body.model_dump(mode="json"),
            actor_id=actor_id,
        )
        return CleanupAuditRecord.model_validate(data)

    async def list_cleanup_runs(
        self,
        project_id: str,
        *,
        limit: int = 20,
        actor_id: str | None = None,
    ) -> list[CleanupAuditRecord]:
        pid = validate_safe_identifier(project_id, "project_id")
        data = await self.client.request(
            "GET",
            f"/api/v1/projects/{pid}/ttl/cleanup/runs",
            params={"limit": limit},
            actor_id=actor_id,
        )
        items = data if isinstance(data, list) else []
        return [CleanupAuditRecord.model_validate(item) for item in items]
