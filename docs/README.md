# Intent-Swarm-Commander: Documentation Hub

Welcome to the **Intent-Swarm-Commander (ISC v0.3.0)** architectural and operational documentation suite, synchronized with **Poor Man's Defense Lakehouse (PMDL v0.3.0)**.

---

## Documentation Index

| Document | Primary Audience | Scope & Key Contents |
| :--- | :--- | :--- |
| **[System Architecture](system_architecture.md)** | System Architects, Engineers | The compliant 7-step pipeline (MCP, HITL, Guardian Critic), 3-tier system architecture, and PMDL v0.3 hybrid control/data plane (`retention` & `pipeline` domains, fail-fast `503`). |
| **[Data Flows & Sequence Diagrams](data_flows.md)** | Developers, Integrators | Sequence diagrams for SMEAC submission, multi-agent decomposition, safety verification, HITL approval, edge flight execution, telemetry loops, and JIT auth. |
| **[Deployment Architecture](deployment.md)** | DevOps, Field Engineers | Infrastructure topologies across Command Post (including `pmdl_api`, `pmdl_postgres`, `pmdl_redis`, `pmdl_minio`, `pmdl_memgraph`, `pmdl_mosquitto` on `c2-shared-net`), Tactical Edge, Simulation, resource caps, and Docker image hygiene. |
| **[Domain-Driven Design (DDD)](domain_driven_design.md)** | Backend Engineers, Domain Experts | Strategic Bounded Contexts, Ubiquitous Language, Context Map, Aggregates, Entities, Value Objects, and the `uservice-template` clean architecture layers. |
| **[System, Service & Entity Overview](service_and_entity_overview.md)** | Database Admins, API Consumers | Detailed service-by-service catalog, API endpoints, Entity-Relationship (ER) diagram, table schemas, constraints, and state transition lifecycles. |
| **[PMDL Integration Analysis](analysis/compatibility_with_pmdl.md)** | Strategic Planners, Data Engineers | Reconciled ISC v0.3.0 + PMDL v0.3.0 integration architecture, covering MQTT/Parquet/Memgraph/AAR baseline plus v0.2.0 TTL retention governance and v0.3.0 pipeline resource limits. |

---

## Core System Architecture Quick Summary

```mermaid
graph LR
    %% Declarations
    GUI["Tactical Web Dashboard (:8080)"]
    API["FastAPI Backend (:8000)"]
    Temporal["Temporal Workflow Engine (:7233)"]
    Postgres["PostgreSQL Store (:5432)"]
    EdgeAPI["Edge Drone Node (:8090)"]
    PX4Sim["PX4 Autopilot & Gazebo Sim"]

    %% Edges
    GUI <-->|"REST / Telemetry"| API
    API <-->|"Durable Saga"| Temporal
    Temporal <--> Postgres
    API -->|"Target & Mission Dispatch"| EdgeAPI
    EdgeAPI --> PX4Sim
```

