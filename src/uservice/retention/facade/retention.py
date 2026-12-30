"""Retention Domain Facade — PMDL v0.2.0 TTL, Holds, Restore, and Cleanup governance."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import os
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from src.uservice.base.facade.base import DomainFacade
from src.uservice.base.pmdl_client import PmdlControlPlaneClient, PmdlNotFoundError
from src.uservice.security.jwt import verify_scope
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
from src.uservice.retention.operations.pmdl_retention import PmdlRetentionOperations

SWARM_TELEMETRY_DATASET_ID = "swarm_telemetry"
_HIDDEN_LIFECYCLE_STATES = frozenset({"SOFT_DELETED", "EXPIRED", "PURGED"})


class RetentionFacade(DomainFacade):
    """Unified C2 facade orchestrating PMDL v0.2.0 retention governance."""

    def __init__(
        self,
        session: AsyncSession | None,
        user: dict[str, Any],
        pmdl_client: PmdlControlPlaneClient,
    ) -> None:
        super().__init__(session=session, user=user)  # type: ignore[arg-type]
        self.pmdl_client = pmdl_client
        self.ops = PmdlRetentionOperations(pmdl_client)

    @classmethod
    async def create(
        cls,
        session: AsyncSession | None,
        user: dict[str, Any],
        pmdl_client: PmdlControlPlaneClient,
    ) -> "RetentionFacade":
        return cls(session=session, user=user, pmdl_client=pmdl_client)

    @property
    def _actor_id(self) -> str:
        return str(self.user.get("sub") or "commander")

    async def get_summary(self, project_id: str) -> ProjectRetentionSummary:
        self.require_scope("retention:read")
        self.assert_project_access(project_id)
        return await self.ops.get_summary(project_id, actor_id=self._actor_id)

    async def get_dataset_ttl(
        self,
        project_id: str,
        dataset_id: str,
        *,
        tier: StorageTier = "BRONZE",
        allow_analytics_scope: bool = False,
    ) -> DatasetRetentionState:
        if allow_analytics_scope:
            if not any(
                verify_scope(self.user, s) for s in ("retention:read", "analytics:read", "threat:read")
            ):
                raise PermissionError(
                    "Missing required scope: one of ('retention:read', 'analytics:read', 'threat:read')"
                )
        else:
            self.require_scope("retention:read")
        self.assert_project_access(project_id)
        return await self.ops.get_dataset_ttl(
            project_id, dataset_id, tier=tier, actor_id=self._actor_id
        )

    async def set_dataset_ttl(
        self,
        project_id: str,
        dataset_id: str,
        body: DatasetTTLSetRequest,
    ) -> DatasetRetentionState:
        self.require_scope("retention:write")
        self.assert_project_access(project_id)
        return await self.ops.set_dataset_ttl(project_id, dataset_id, body, actor_id=self._actor_id)

    async def clear_dataset_ttl(
        self,
        project_id: str,
        dataset_id: str,
        *,
        tier: StorageTier = "BRONZE",
    ) -> DatasetRetentionState:
        self.require_scope("retention:write")
        self.assert_project_access(project_id)
        return await self.ops.clear_dataset_ttl(
            project_id, dataset_id, tier=tier, actor_id=self._actor_id
        )

    async def set_project_defaults(
        self,
        project_id: str,
        body: ProjectTTLDefaultsRequest,
    ) -> dict[str, Any]:
        self.require_scope("retention:write")
        self.assert_project_access(project_id)
        return await self.ops.set_project_defaults(project_id, body, actor_id=self._actor_id)

    async def set_dataset_hold(
        self,
        project_id: str,
        dataset_id: str,
        body: RetentionHoldRequest,
    ) -> DatasetRetentionState:
        self.require_scope("retention:write")
        self.assert_project_access(project_id)
        return await self.ops.set_dataset_hold(project_id, dataset_id, body, actor_id=self._actor_id)

    async def set_project_hold(
        self,
        project_id: str,
        body: RetentionHoldRequest,
    ) -> dict[str, Any]:
        self.require_scope("retention:write")
        self.assert_project_access(project_id)
        return await self.ops.set_project_hold(project_id, body, actor_id=self._actor_id)

    async def restore_dataset(
        self,
        project_id: str,
        dataset_id: str,
        body: DatasetRestoreRequest,
    ) -> DatasetRetentionState:
        self.require_scope("retention:write")
        self.assert_project_access(project_id)
        return await self.ops.restore_dataset(project_id, dataset_id, body, actor_id=self._actor_id)

    async def trigger_cleanup(
        self,
        project_id: str,
        body: CleanupTriggerRequest,
    ) -> CleanupAuditRecord:
        if body.dry_run:
            self.require_scope("retention:read")
        else:
            self.require_scope("retention:write")
        self.assert_project_access(project_id)
        return await self.ops.trigger_cleanup(project_id, body, actor_id=self._actor_id)

    async def list_cleanup_runs(
        self,
        project_id: str,
        *,
        limit: int = 20,
    ) -> list[CleanupAuditRecord]:
        self.require_scope("retention:read")
        self.assert_project_access(project_id)
        return await self.ops.list_cleanup_runs(project_id, limit=limit, actor_id=self._actor_id)

    async def ensure_swarm_telemetry_ttl(self, project_id: str) -> DatasetRetentionState:
        """Auto-configure event-timestamp TTL (30d rolling default) for swarm_telemetry if unset."""
        self.require_scope("retention:write")
        self.assert_project_access(project_id)
        try:
            current = await self.ops.get_dataset_ttl(
                project_id,
                SWARM_TELEMETRY_DATASET_ID,
                tier="BRONZE",
                actor_id=self._actor_id,
            )
            if current.policy_source == "DATASET_EXPLICIT":
                return current
        except PmdlNotFoundError:
            pass

        default_ttl = os.getenv("ISC_TELEMETRY_DEFAULT_TTL", "30d").strip() or "30d"
        req = DatasetTTLSetRequest(
            tier="BRONZE",
            ttl_expression=default_ttl,
            granularity="TIMESTAMP_COLUMN",
            timestamp_column="timestamp",
            grace_period_expression="24h",
        )
        return await self.ops.set_dataset_ttl(
            project_id,
            SWARM_TELEMETRY_DATASET_ID,
            req,
            actor_id=self._actor_id,
        )

    async def resolve_read_cutoff(
        self,
        project_id: str,
        *,
        dataset_id: str = SWARM_TELEMETRY_DATASET_ID,
        tier: StorageTier = "BRONZE",
        now_utc: datetime | None = None,
    ) -> tuple[bool, datetime | None, DatasetRetentionState]:
        """Resolve read-time TTL enforcement for AAR, SMEAC copilot, and target lineage queries.

        Returns `(is_hidden, ttl_cutoff_ts, state)`:
        - `is_hidden=True` when dataset is SOFT_DELETED, EXPIRED, or PURGED (zero rows returned).
        - `ttl_cutoff_ts` is `now_utc - effective_ttl_seconds` when granularity is TIMESTAMP_COLUMN.
        - Propagates `PmdlUnavailableError` immediately when PMDL control-plane is unreachable.
        """
        state = await self.get_dataset_ttl(
            project_id,
            dataset_id,
            tier=tier,
            allow_analytics_scope=True,
        )
        if state.lifecycle_status in _HIDDEN_LIFECYCLE_STATES:
            return True, None, state

        now = now_utc or datetime.now(timezone.utc)
        if (
            state.granularity == "TIMESTAMP_COLUMN"
            and state.effective_ttl_seconds is not None
            and state.effective_ttl_seconds > 0
            and not state.retention_hold
        ):
            return False, now - timedelta(seconds=state.effective_ttl_seconds), state
        return False, None, state
