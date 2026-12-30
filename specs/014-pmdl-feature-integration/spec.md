# Feature Specification: PMDL v0.3 Feature Integration & Documentation Update

**Feature Branch**: `014-pmdl-feature-integration`

**Created**: 2026-12-04

**Status**: Draft

**Input**: User description: "Look at thecurrent state of  poor mans defense lakehhouse and check the latest features, since the last time we integrated with it, and update the integration documentation, propose the new integration with the new features added to PMDL. The purpose of this feature is to do the integration and update of the docs."

## Clarifications

### Session 2026-12-30

- Q: How should Intent-Swarm-Commander integrate PMDL v0.2.0 (Dataset/Query TTL & Auto-Cleanup) and v0.3.0 (Pipeline Resource Limits) into the unified stack? → A: PMDL Service Orchestration (Hybrid Control/Data Plane) — add PMDL's control-plane service to the co-located deployment stack and have ISC's unified C2 backend orchestrate retention policies, cleanup jobs, and resource-bounded pipeline runs via PMDL's service interface, while keeping ISC's existing direct low-latency telemetry and threat data paths.
- Q: Which operator interfaces should this feature deliver for managing PMDL retention policies, holds, cleanup runs, and pipeline resource limits? → A: Unified C2 Backend API + Tactical Dashboard UI — expose retention/TTL, holds, cleanup preview/history, and pipeline resource-limit/OOM views through both ISC's backend service and dedicated Tactical Dashboard UI controls.
- Q: When a theater's swarm telemetry dataset is initialized or first archived, how should its default retention granularity be configured? → A: Auto-Configure Event-Timestamp Granularity — automatically configure swarm telemetry datasets with event-timestamp row/partition TTL pruning (30-day raw default), while non-time-series datasets (snapshots, static mission artifacts) use whole-dataset ingestion-age defaults.
- Q: How should ISC behave if the PMDL control-plane service is unreachable during a retention, pipeline, or AAR query operation? → A: Strict Fail-Fast Across All Operations — immediately return an explicit service-unavailable error for retention mutations, pipeline runs, and TTL-enforced AAR/planning queries whenever PMDL's control-plane service is unreachable (never serving unverified/potentially expired data).
- Q: In addition to updating the Markdown documentation suite, should this feature also regenerate the printable Architecture PDF? → A: Update Markdown suite and delete the printable Architecture PDF — update all Markdown guides and remove the deprecated PDF artifact and its references.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Mission Telemetry, Snapshot & Query Data Retention Governance (Priority: P1)

As a theater commander or mission data administrator, I want to configure, inspect, and enforce Time-To-Live (TTL) retention policies on archived swarm telemetry streams, target detection snapshots, tactical knowledge observations, and After-Action Review (AAR) query outputs through Intent-Swarm-Commander's unified command-and-control experience, so that operational storage stays bounded on forward-deployed hosts and expired intelligence is never surfaced during AAR replay or AI-assisted mission planning.

**Why this priority**: Continuous multi-drone telemetry, visual target snapshots, and analytical query caches accumulate rapidly on resource-constrained tactical nodes. Governing data lifecycles and enforcing expiration boundaries at read time is essential for operational hygiene, storage sustainability, and preventing stale intelligence from influencing new mission orders.

**Independent Test**: Can be fully tested by setting a retention policy on a theater telemetry dataset and on AAR query outputs, letting a portion of the data pass its expiration boundary, and verifying that retention metadata reflects the active policy while subsequent AAR and AI-assisted planning queries immediately exclude all expired datasets, records, and cached results.

**Acceptance Scenarios**:

1. **Given** an active tactical theater with archived swarm telemetry and target detection datasets, **When** an authorized commander or administrator configures a per-dataset TTL duration (using whole-dataset ingestion age or event-timestamp granularity) or sets theater/tier defaults, **Then** the system persists the policy and displays the effective retention duration, policy source, and next expiration boundary when inspected.
2. **Given** an analytical AAR query or AI-assisted mission-planning query that produces cached results, materialized exports, or query audit history, **When** the query artifact is stored, **Then** the system applies a configurable query-data TTL bounded by the theater's maximum retention policy, and immediately invalidates ephemeral query caches if any underlying source dataset expires.
3. **Given** a telemetry dataset, time-series partition, or individual event records whose TTL has elapsed before the next background cleanup cycle runs, **When** an analyst executes an AAR query or invokes AI-assisted mission planning, **Then** the system transparently excludes all expired data at read time so out-of-date telemetry or detections are never returned.
4. **Given** an invalid or below-minimum TTL expression submitted by an operator, **When** the system validates the request, **Then** the request is rejected immediately with a clear validation error.

---

### User Story 2 - Investigative Retention Holds, Soft-Delete Recovery & Automated Cleanup (Priority: P1)

As a mission investigator or compliance officer, I want to place temporary retention holds on mission datasets under active review, recover accidentally expired datasets during a configurable soft-delete grace period, preview upcoming cleanup impact via dry-run reports, and audit automated cleanup runs, so that critical incident evidence is never lost while expired mission data is safely reclaimed across all storage and knowledge layers.

**Why this priority**: Automated deletion in a defense command-and-control platform carries high operational risk if misconfigured. Two-stage soft-delete recovery, investigative holds, dry-run previews, and cross-store lineage preservation are mandatory safeguards before enabling unattended retention cleanup.

**Independent Test**: Can be fully tested by placing a retention hold on an expired mission dataset and confirming a dry-run and live cleanup skip it; releasing the hold to let it enter the soft-delete grace period; restoring it (both explicitly and via TTL extension) to confirm immediate queryability; and allowing a non-held expired dataset to pass its grace period to verify coordinated purge, lineage tombstone preservation, and audit logging.

**Acceptance Scenarios**:

1. **Given** a mission dataset approaching or past its TTL expiration that is part of an active incident review, **When** an authorized investigator places a retention hold with a justification reason, **Then** both scheduled and on-demand cleanup runs skip the dataset and report it as held until the hold is explicitly released.
2. **Given** a non-held dataset whose TTL has expired, **When** automated or on-demand cleanup evaluates it, **Then** the dataset first enters a soft-deleted state (immediately hidden from queries yet recoverable during the configured grace period) before permanent physical removal occurs once the grace period elapses.
3. **Given** a dataset or query artifact in the soft-deleted state within its grace period, **When** an authorized user explicitly restores it (with an extended TTL or hold) or updates its TTL to a non-expired duration, **Then** the item returns to active status and becomes immediately queryable again.
4. **Given** an administrator requesting a cleanup preview or inspecting completed cleanup runs, **When** a dry-run is executed or cleanup history is viewed, **Then** the dry-run reports exact candidate datasets, query artifacts, and reclaimable storage volume without deleting anything, and every cleanup execution records an immutable audit entry with counts, reclaimed bytes, skipped items, and any errors.
5. **Given** an upstream raw telemetry dataset that is permanently purged after its grace period, **When** operators inspect downstream mission reports or tactical entity lineage, **Then** lightweight lineage tombstones preserve provenance and any tactical knowledge entities still referenced by other active missions remain intact.

---

### User Story 3 - Resource-Bounded Tactical Data Pipelines & OOM Observability (Priority: P2)

As a platform administrator or tactical data operator, I want to configure per-pipeline default CPU and memory allocations and per-run resource overrides for lakehouse data pipelines invoked for missions, enforced against administrator hard maximum caps with clear Out-of-Memory (OOM) failure diagnostics, so that heavy analytical or sensor-fusion processing jobs cannot starve flight-critical command-and-control services on the host.

**Why this priority**: Forward-deployed command-and-control hosts run flight orchestration, threat gating, and lakehouse processing side by side under strict memory budgets. Enforceable CPU and memory caps with explicit OOM reporting protect real-time mission safety while giving operators flexibility to tune heavy analytical workloads.

**Independent Test**: Can be fully tested by registering a tactical data pipeline with default CPU and memory limits, triggering runs with omitted overrides (verifying fallback precedence), custom within-cap overrides, over-cap requests under both reject and clamp policies, and a memory-exceeding workload, verifying that run history accurately reports effective limits, clamping status, and explicit OOM failure details.

**Acceptance Scenarios**:

1. **Given** a registered tactical data pipeline, **When** an operator submits a pipeline run with custom CPU and/or memory limits within administrator hard caps, **Then** the pipeline executes constrained to those exact requested limits, resolving any omitted dimension through the precedence order `per-run request -> pipeline default -> system default`.
2. **Given** administrator-configured hard maximum caps for CPU and memory and the default reject overflow policy, **When** an operator requests a pipeline default or run allocation exceeding either cap (or below minimum operational floors), **Then** the system rejects the request before execution with an actionable message stating the requested value and the permitted bound.
3. **Given** the clamp overflow policy is enabled by an administrator, **When** an operator submits a run request exceeding a hard cap, **Then** the system clamps the excessive resource to the hard cap, executes the run safely within bounds, and records both the requested and effective (clamped) limits on the run record.
4. **Given** a pipeline execution that exceeds its enforced memory limit at runtime and is terminated for running out of memory, **When** an operator inspects the pipeline run status or history, **Then** the run is reported as failed with an explicit out-of-memory diagnostic message citing the enforced memory limit.

---

### User Story 4 - Reconciled PMDL Integration & Architecture Documentation (Priority: P2)

As a system architect, field engineer, or integrator evaluating or deploying Intent-Swarm-Commander alongside Poor Man's Defense Lakehouse, I want the Markdown integration analysis, system architecture, deployment guide, and documentation hub to accurately reflect the current implemented baseline of both systems (including PMDL's retention governance and pipeline resource-limit capabilities)—and I want the deprecated printable architecture PDF artifact removed—so that operational decisions, deployment plans, and onboarding rely solely on truthful, synchronized Markdown documentation.

**Why this priority**: Existing integration documentation still describes Intent-Swarm-Commander as pre-integration (ephemeral in-memory state, polling-only telemetry, static geofences), omits PMDL's v0.2.0 retention governance and v0.3.0 pipeline resource-limit capabilities, and links to a stale PDF artifact. Keeping Markdown architecture and deployment guides synchronized while removing the unmaintained PDF prevents misconfiguration and architectural drift.

**Independent Test**: Can be fully tested by reviewing the updated Markdown integration analysis, system architecture, deployment guide, and documentation hub against the implemented capabilities of both platforms, confirming that outdated pre-integration claims are replaced with current state descriptions, new retention and resource-limit integration blueprints and operational guidance are documented, the deprecated printable PDF and its links are removed, and all cross-document references and version headers are consistent.

**Acceptance Scenarios**:

1. **Given** the PMDL compatibility and integration analysis document, **When** an architect reviews it after this update, **Then** it accurately reflects the currently implemented integration baseline, updates the partner platform version and capability matrix to v0.3.0, and details the integration design, operational workflows, trade-offs, and rollout plan for dataset/query TTL governance and pipeline resource limits.
2. **Given** Intent-Swarm-Commander's Markdown system architecture, deployment guide, and documentation hub, **When** a field engineer prepares a deployment or reviews system boundaries, **Then** all documents consistently describe unified command-and-control exposure of retention and pipeline resource controls, host resource-budget safeguards, configuration settings, and accurate cross-links, with the deprecated printable PDF artifact and all references to it removed.

---

### Edge Cases

- **In-Use Mission Data During Cleanup**: When an active AAR replay, running data pipeline, or live mission ingestion job is accessing a dataset at the exact moment its TTL expires, automated cleanup must defer or skip purging that dataset until the active operation completes so active reads are never corrupted.
- **Shared Tactical Entities Across Missions**: When a single mission's telemetry or detection dataset expires and is purged, tracked tactical entities in the knowledge store that are also referenced by another active mission must only lose the expired dataset's provenance reference and must not be deleted until zero active references remain.
- **Late-Arriving Disconnected-Operation Telemetry**: When an edge drone reconnects after a communications blackout and replays locally spooled telemetry whose event timestamps are older than the dataset's event-timestamp TTL boundary, read-time filtering must handle expired records consistently without causing errors or premature deletion of freshly appended valid records.
- **Saved Pipeline Defaults Exceeding Lowered Hard Caps**: If an administrator lowers the host's hard maximum CPU or memory cap below a previously saved pipeline default or system default, runtime limit resolution must clamp the effective fallback to the active hard cap so no pipeline run can ever exceed current host limits.
- **Malformed or Below-Floor Resource Specifications**: Requests with zero, negative, malformed, or below-floor CPU or memory values (below minimum viable execution thresholds) must be rejected immediately regardless of whether the reject or clamp overflow policy is active.
- **PMDL Control-Plane Unreachability**: If PMDL's control-plane service is unreachable during a retention mutation, pipeline run request, or TTL-enforced AAR/planning query, the system must immediately return an explicit service-unavailable error rather than silently falling back or serving unverified, potentially expired data.
- **Cross-Repository Version & Documentation Drift**: Documentation must clearly record the synchronized versions of both platforms and distinguish implemented baseline capabilities from newly integrated capabilities so future upgrades can be audited cleanly.

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The system MUST include PMDL's control-plane service in the co-located deployment stack and expose dataset retention (TTL) lifecycle management, holds, cleanup preview/history, and pipeline resource-limit/OOM views through both Intent-Swarm-Commander's unified command-and-control backend service and dedicated Tactical Dashboard UI controls—orchestrating these operations via PMDL's service interface while preserving ISC's existing direct low-latency telemetry and threat data paths—so authorized theater owners and administrators can set, update, inspect, and clear per-dataset TTL policies as well as theater-level and storage-tier defaults.
- **FR-002**: Dataset retention policies MUST support human-readable duration expressions (including permanent/infinite retention) and selectable expiration granularity: upon theater/mission initialization, swarm telemetry datasets MUST be automatically configured with event-timestamp row/partition TTL pruning (30-day raw rolling default), while non-time-series datasets (such as target snapshots and static mission artifacts) MUST default to whole-dataset/partition ingestion age (resetting on overwrite and tracking per-batch ingestion time on append).
- **FR-003**: The system MUST govern query data artifacts—including cached AAR analytical results, AI-assisted mission planning caches, materialized query exports, and query audit logs—with configurable TTLs bounded by theater maximums, automatically invalidating ephemeral caches whenever an underlying source dataset expires while governing materialized exports and audit logs independently by their own TTLs.
- **FR-004**: Analytical AAR queries, target lineage lookups, and AI-assisted mission planning queries MUST enforce TTL boundaries transparently at read time, immediately excluding expired or soft-deleted datasets, partitions, records, and graph observations even before background physical cleanup runs.
- **FR-005**: The system MUST support placing and releasing investigative Retention Holds on individual mission datasets or entire theaters, suspending TTL expiration and preventing both scheduled and on-demand cleanup from deleting held assets until lifted.
- **FR-006**: Automated and on-demand cleanup MUST follow a two-stage deletion lifecycle—transitioning expired items to a recoverable soft-deleted state for a configurable grace period before permanent multi-store purge—and MUST support restoring soft-deleted items during the grace period either explicitly (with an extended TTL or hold) or implicitly when an authorized user extends the TTL or applies a hold.
- **FR-007**: The system MUST provide an on-demand cleanup preview (dry-run) capability that reports candidate datasets, query artifacts, knowledge graph elements, and estimated reclaimable storage volume without modifying data, and MUST record an immutable audit history for every scheduled, manual, and dry-run cleanup execution.
- **FR-008**: Permanent purging of expired mission datasets MUST coordinate cleanup across object archives, tactical knowledge graph entities (using reference counting so entities shared with active missions are preserved), and discovery indexes, while retaining lightweight lineage tombstones for surviving downstream datasets and deferring cleanup for any dataset locked by an active query or pipeline.
- **FR-009**: The system MUST integrate pipeline resource governance so authorized operators can configure optional pipeline-level default CPU and memory limits and specify optional per-run CPU and memory overrides, resolved independently per resource in the order `per-run request -> pipeline default -> system default`.
- **FR-010**: The system MUST enforce administrator-configurable system default resource limits, hard maximum CPU and memory caps, minimum operational floors, and a configurable cap overflow policy (rejecting over-cap requests by default, or clamping to the hard cap when configured), normalizing human-readable memory units before validation and clamping any saved or system defaults that exceed lowered active hard caps.
- **FR-011**: The system MUST persist and surface applied pipeline resource allocations (effective CPU and memory limits, requested values, resolution source, and clamping status) in pipeline run status and history, and MUST report memory-limit terminations as failed runs with explicit out-of-memory diagnostic messages citing the enforced memory limit.
- **FR-012**: All retention governance, cleanup management, and pipeline resource-limit operations MUST strictly enforce theater/project isolation and role-based access controls, permitting only authorized owners/administrators to modify policies, toggle holds, trigger live cleanups, or alter hard caps while allowing regular operators to inspect statuses, run dry-run previews, and view run history within their authorized theaters.
- **FR-013**: All new production integration capabilities MUST follow single-path, authentic execution against real domain models and lakehouse services with zero mock implementations, silent fallbacks, or conditional degraded bypasses in production modules—immediately returning an explicit service-unavailable error for retention mutations, pipeline runs, and TTL-enforced AAR/planning queries whenever PMDL's control-plane service is unreachable—and all automated verification tests MUST execute hermetically without live outbound network calls.
- **FR-014**: The system MUST update Intent-Swarm-Commander's PMDL integration analysis documentation to reconcile the currently implemented baseline (replacing outdated pre-integration descriptions), record synchronization with PMDL v0.3.0, and document the architecture, operational workflows, trade-offs, latency/resource impacts, and integration design for dataset/query TTL governance and pipeline resource limits.
- **FR-015**: The system MUST update Intent-Swarm-Commander's companion Markdown architecture, deployment, and documentation-index guides so that all references to lakehouse capabilities, host resource-budget governance, configuration parameters, and cross-document links are accurate and consistent across the repository, and MUST delete the deprecated printable architecture PDF artifact along with all references to it.

### Key Entities

- **RetentionPolicy**: Governance rule attached to a theater, storage tier, mission dataset, or query artifact category, capturing target scope, retention duration, expiration granularity (ingestion age vs. event timestamp), soft-delete grace period, and active hold status.
- **MissionDatasetLifecycle**: Current retention state of an archived mission dataset or telemetry partition, including theater identifier, effective TTL, policy source (explicit vs. inherited), reference timestamp, computed expiration boundary, lifecycle status (active, expiring soon, held, soft-deleted, purged, or pending retry), and hold justification.
- **QueryArtifactLifecycle**: Tracked analytical or AI-planning output artifact (ephemeral query cache, semantic planning cache, materialized AAR export, or query audit log), capturing creation time, assigned TTL, expiration boundary, source dataset dependencies, and storage size.
- **CleanupAuditRecord**: Immutable record of a scheduled, manual, or dry-run retention cleanup execution, capturing trigger type, theater scope, timestamps, completion status, counts of datasets/artifacts/graph elements purged or skipped, reclaimed storage volume, and error diagnostics.
- **PipelineResourceProfile**: Administrator and pipeline-level compute governance configuration, capturing system default CPU/memory allocations, hard maximum CPU/memory caps, minimum operational floors, cap overflow policy (reject or clamp), and optional per-pipeline default limits.
- **PipelineRunAllocation**: Resolved resource allocation and execution outcome for a specific tactical pipeline run, capturing requested vs. effective CPU and memory limits, resolution source, clamping indicator, and out-of-memory diagnostic details if memory exhaustion occurred.
- **IntegrationDocumentationSuite**: Synchronized set of architecture, deployment, integration analysis, and index documents reflecting the verified integration baseline and newly integrated capabilities.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: Authorized operators can configure, update, or inspect a dataset or query-data TTL policy and place or release a retention hold through the command-and-control platform in under 2 seconds.
- **SC-002**: 100% of expired or soft-deleted mission datasets, time-series telemetry records, and ephemeral query caches are excluded from AAR and AI-assisted planning responses immediately after their expiration boundary elapses, prior to background physical purge.
- **SC-003**: 100% of mission datasets placed under a retention hold or actively locked by a running query or pipeline are protected from deletion during automated and on-demand cleanup cycles, and 100% of soft-deleted datasets restored within their grace period return to active queryable state without data loss.
- **SC-004**: 100% of cleanup executions (scheduled, manual, and dry-run) produce complete, queryable audit records, and dry-run previews across up to 1,000 datasets complete in under 5 seconds while accurately predicting the items and byte volume reclaimed by an immediate live run.
- **SC-005**: 100% of tactical data pipeline runs enforce resolved CPU and memory limits within active administrator hard caps (rejecting over-cap requests in under 1 second under reject policy, or clamping strictly to the cap under clamp policy), and 100% of out-of-memory terminations surface an explicit diagnostic message citing the applied memory limit.
- **SC-006**: Integrating retention cleanup and bounded pipeline execution keeps total host resource utilization within the single-host tactical operating budget without degrading flight-critical command-and-control responsiveness.
- **SC-007**: 100% of the Markdown integration analysis, system architecture, deployment, and index documentation reflects the current implemented baseline and PMDL v0.3.0 capabilities, with the deprecated printable architecture PDF artifact and its references completely removed and zero outdated pre-integration claims or broken cross-document links remaining.

## Assumptions

- Out-of-the-box retention defaults align with PMDL v0.2.0 standards unless overridden at the theater or dataset level (raw/Bronze telemetry: 30 days; cleansed/Silver datasets: 90 days; aggregated/Gold datasets: 365 days or permanent; ephemeral query caches: 1 hour; materialized AAR exports: 7 days; query audit history: 30 days; soft-delete grace period: 24 hours).
- Out-of-the-box pipeline resource governance defaults align with PMDL v0.3.0 single-host bounds unless overridden by administrators (system defaults: `2.0` CPU cores and `2g` memory; administrator hard maximum caps: `4.0` CPU cores and `4g` memory; minimum operational floors: `0.1` CPU cores and `64m` memory; default cap overflow policy: `reject`).
- The Tactical Dashboard continues to communicate exclusively through Intent-Swarm-Commander's unified command-and-control service boundary rather than calling lakehouse services directly, preserving centralized authentication, auditing, and theater isolation.
- Tactical data isolation remains scoped at the Theater / Project level (binding to a default theater when unspecified), matching the established integration model.
- Existing lakehouse integrations (push telemetry streaming, persistent archival, dynamic threat gating, edge vision target lineage, and AAR replay) remain intact and backwards-compatible; datasets and pipelines created prior to this feature seamlessly inherit configured tier and system defaults.
- All production changes will adhere to the project's single-path production purity and hermetic test-isolation governance principles.
