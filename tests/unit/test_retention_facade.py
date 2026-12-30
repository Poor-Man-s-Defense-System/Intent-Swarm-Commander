"""Hermetic unit tests for RetentionFacade and read-time TTL enforcement across AAR, SMEAC, and Threat."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
import pytest

from src.uservice.analytics.facade.analytics import AnalyticsFacade
from src.uservice.base.pmdl_client import (
    PmdlConflictError,
    PmdlControlPlaneClient,
    PmdlUnavailableError,
)
from src.uservice.retention.facade.retention import RetentionFacade
from src.uservice.retention.models.contract.retention import (
    CleanupTriggerRequest,
    DatasetRestoreRequest,
    DatasetTTLSetRequest,
    RetentionHoldRequest,
)
from src.uservice.smeac.models.contract.schemas import SmeacDraftRequest
from src.uservice.smeac.operations.copilot import SmeacCopilot
from src.uservice.threat.facade.threat import ThreatFacade


def _make_client(handler) -> PmdlControlPlaneClient:
    return PmdlControlPlaneClient(
        base_url="http://pmdl.test",
        api_token="test-token",
        transport=httpx.MockTransport(handler),
    )


def _active_ttl_payload(
    *,
    policy_source: str = "DATASET_EXPLICIT",
    lifecycle_status: str = "ACTIVE",
    granularity: str = "TIMESTAMP_COLUMN",
    ttl_seconds: int = 86400 * 30,
    retention_hold: bool = False,
) -> dict[str, Any]:
    return {
        "project_id": "default-theater",
        "dataset_id": "swarm_telemetry",
        "tier": "BRONZE",
        "policy_source": policy_source,
        "effective_ttl_expression": "30d",
        "effective_ttl_seconds": ttl_seconds,
        "granularity": granularity,
        "timestamp_column": "timestamp" if granularity == "TIMESTAMP_COLUMN" else None,
        "grace_period_expression": "24h",
        "grace_period_seconds": 86400,
        "retention_hold": retention_hold,
        "lifecycle_status": lifecycle_status,
        "auto_restored": False,
    }


@pytest.mark.asyncio
async def test_ensure_swarm_telemetry_ttl_auto_configures_when_not_explicit():
    calls: list[tuple[str, str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.method, request.url.path, request.content.decode()))
        if request.method == "GET":
            return httpx.Response(200, json=_active_ttl_payload(policy_source="TIER_DEFAULT", granularity="INGESTION_AGE"))
        if request.method == "PUT":
            return httpx.Response(200, json=_active_ttl_payload(policy_source="DATASET_EXPLICIT", granularity="TIMESTAMP_COLUMN"))
        return httpx.Response(404)

    client = _make_client(handler)
    facade = RetentionFacade(
        session=None,
        user={"sub": "cmd-1", "scope": "retention:read retention:write"},
        pmdl_client=client,
    )
    state = await facade.ensure_swarm_telemetry_ttl("default-theater")
    await client.close()

    assert state.granularity == "TIMESTAMP_COLUMN"
    assert state.timestamp_column == "timestamp"
    assert [c[0] for c in calls] == ["GET", "PUT"]


@pytest.mark.asyncio
async def test_retention_rbac_and_cleanup_scope_split():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "run_id": "run-1",
                "trigger_type": "DRY_RUN",
                "project_id": "default-theater",
                "initiated_by": "analyst-1",
                "status": "SUCCESS",
                "datasets_evaluated": 3,
                "skipped_held_count": 1,
                "bytes_reclaimed": 1024,
                "started_at": "2026-12-30T10:00:00Z",
            },
        )

    client = _make_client(handler)
    readonly_facade = RetentionFacade(
        session=None,
        user={"sub": "analyst-1", "scope": "retention:read"},
        pmdl_client=client,
    )
    # Dry-run permitted with retention:read
    dry = await readonly_facade.trigger_cleanup("default-theater", CleanupTriggerRequest(dry_run=True))
    assert dry.trigger_type == "DRY_RUN"

    # Live cleanup forbidden without retention:write
    with pytest.raises(PermissionError):
        await readonly_facade.trigger_cleanup("default-theater", CleanupTriggerRequest(dry_run=False))

    # Mutations forbidden without retention:write
    with pytest.raises(PermissionError):
        await readonly_facade.set_dataset_ttl(
            "default-theater", "swarm_telemetry", DatasetTTLSetRequest(ttl_expression="7d")
        )
    await client.close()


@pytest.mark.asyncio
async def test_hold_restore_and_purged_conflict():
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/hold"):
            return httpx.Response(200, json=_active_ttl_payload(lifecycle_status="HELD", retention_hold=True))
        if request.url.path.endswith("/restore"):
            return httpx.Response(409, json={"detail": "Dataset has already been permanently PURGED."})
        return httpx.Response(404)

    client = _make_client(handler)
    facade = RetentionFacade(
        session=None,
        user={"sub": "cmd-1", "scope": "retention:read retention:write"},
        pmdl_client=client,
    )
    held = await facade.set_dataset_hold(
        "default-theater", "swarm_telemetry", RetentionHoldRequest(retention_hold=True, reason="INC-1")
    )
    assert held.lifecycle_status == "HELD"
    assert held.retention_hold is True

    with pytest.raises(PmdlConflictError):
        await facade.restore_dataset(
            "default-theater", "swarm_telemetry", DatasetRestoreRequest(ttl_expression="60d")
        )
    await client.close()


@pytest.mark.asyncio
async def test_fail_fast_pmdl_unavailable_error():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    client = _make_client(handler)
    facade = RetentionFacade(
        session=None,
        user={"sub": "cmd-1", "scope": "retention:read"},
        pmdl_client=client,
    )
    with pytest.raises(PmdlUnavailableError):
        await facade.resolve_read_cutoff("default-theater")
    await client.close()


@pytest.mark.asyncio
async def test_aar_smeac_and_threat_read_time_ttl_enforcement():
    # 1. SOFT_DELETED dataset hides AAR rows immediately without hitting runner
    def soft_deleted_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_active_ttl_payload(lifecycle_status="SOFT_DELETED"))

    client_hidden = _make_client(soft_deleted_handler)
    a_facade = AnalyticsFacade(
        session=None,
        user={"sub": "analyst", "scope": "analytics:read retention:read"},
        minio_store=object(),  # type: ignore[arg-type]
        graph_client=object(),
        pmdl_client=client_hidden,
    )
    res = await a_facade.run_aar(project_id="default-theater", query_type="summary")
    assert res.rows == []
    assert a_facade.last_ttl_meta["ttl_enforced"] is True

    # 2. SMEAC Copilot excludes stale targets older than cutoff
    def active_1h_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=_active_ttl_payload(ttl_seconds=3600))

    client_1h = _make_client(active_1h_handler)
    ret_facade = RetentionFacade(
        session=None,
        user={"sub": "cmd", "scope": "retention:read"},
        pmdl_client=client_1h,
    )
    old_ts = (datetime.now(timezone.utc) - timedelta(hours=5)).isoformat()
    fresh_ts = (datetime.now(timezone.utc) - timedelta(minutes=5)).isoformat()

    async def fake_llm(**kwargs):
        return {
            "situation": f"Targets: {kwargs['targets_desc']}",
            "mission": "Recon",
            "execution": "Fly",
            "admin_logistics": "OK",
            "command_signal": "OK",
        }

    is_hidden, cutoff_ts, _state = await ret_facade.resolve_read_cutoff("default-theater")
    copilot = SmeacCopilot(llm_synthesizer=fake_llm)
    draft, meta = await copilot.generate_draft(
        SmeacDraftRequest(project_id="default-theater", commander_intent="Recon sector"),
        targets_data=[
            {"target_id": "t-old", "canonical_class": "tank", "last_lat": 48.8, "last_lon": 2.2, "status": "unconfirmed", "last_seen": old_ts},
            {"target_id": "t-fresh", "canonical_class": "truck", "last_lat": 48.8, "last_lon": 2.2, "status": "confirmed", "last_seen": fresh_ts},
        ],
        ttl_enforced=True,
        ttl_cutoff_ts=cutoff_ts,
        dataset_hidden=is_hidden,
    )
    assert meta["ttl_enforced"] is True
    assert any(c.source_id == "t-fresh" for c in draft.source_citations)
    assert all(c.source_id != "t-old" for c in draft.source_citations)

    # 3. ThreatFacade list_targets returns empty when dataset is SOFT_DELETED
    t_facade = ThreatFacade(
        session=None,
        user={"sub": "analyst", "scope": "threat:read retention:read"},
        graph_client=object(),  # type: ignore[arg-type]
        pmdl_client=client_hidden,
    )
    targets = await t_facade.list_targets(project_id="default-theater")
    assert targets.items == []

    await client_hidden.close()
    await client_1h.close()
