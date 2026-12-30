# Intent-Swarm-Commander (`v0.3.0`)

A tactical multi-drone swarm command-and-control (C2 / C4ISR) orchestration platform translating high-level military intents (**SMEAC**) into verified, coordinated multi-drone missions using Pydantic-AI multi-agent pipelines, Temporal durable workflows, and **Poor Man's Defense Lakehouse (PMDL v0.3.0)**.

## Key Capabilities

- **SMEAC Intent Decomposition & HITL Safety Gate**: Multi-agent intent parsing, deterministic SORA 2.5 / Memgraph dynamic threat gating, and mandatory Human-in-the-Loop (HITL) sign-off.
- **Edge Autonomy & Vision Perception**: Headless PX4 SITL / Gazebo simulation, YOLO-E target detection with cropped MinIO evidence snapshots, edge obstacle avoidance, and adaptive corridor path discovery.
- **PMDL v0.3.0 Hybrid Control/Data Plane**:
  - **Low-Latency Data Plane**: Push MQTT telemetry (`pmdl_mosquitto`), Parquet archival (`pmdl_minio`), sub-second DuckDB AAR & Mission Replay UI with Ed25519-signed audit bundles, and dynamic Memgraph threat/target graphs (`pmdl_memgraph`).
  - **Retention & TTL Governance (`/api/v1/retention/*`)**: Per-dataset and query-data TTL policies, automatic `30d` event-timestamp pruning on `swarm_telemetry`, transparent read-time TTL enforcement across AAR, SMEAC Copilot, and target lineage with strict fail-fast `503`, investigative Retention Holds, two-stage `SOFT_DELETED` grace-period restoration, dry-run/live cleanup, and immutable audit history.
  - **Resource-Bounded Tactical Pipelines (`/api/v1/pipelines/*`)**: Per-pipeline default CPU/memory allocations and per-run overrides (`run -> pipeline -> system`), minimum operational floors (`0.1` CPU / `64m` RAM), administrator hard caps (`reject`/`clamp`), and explicit Out-of-Memory (`exit_code: 137`) diagnostics.

## Local Development (Docker Compose)

The entire Intent-Swarm-Commander + PMDL v0.3.0 ecosystem can be run locally using Docker Compose.

### Prerequisites

- Docker Engine & Docker Compose v2.20+
- Python 3.11+ (for local tests and tooling)
- Optional: NVIDIA Container Toolkit + X11/Wayland (only for GUI Gazebo rendering; headless SITL works CPU-only)

### Quickstart

```bash
# Configure environment
cp .env.example .env

# Build and start the unified ISC + PMDL stack
docker compose build
docker compose up -d

# Verify services
docker compose ps
```

### Accessing the Ecosystem

- **Tactical Dashboard**: `http://localhost:8080`
- **ISC Backend API**: `http://localhost:8000`
- **PMDL Control-Plane API**: `http://localhost:8001`
- **Edge Node API**: `http://localhost:8090`
- **Temporal Server / UI**: `localhost:7233` / `http://localhost:8233`
- **MinIO S3 API / Console**: `http://localhost:9000` / `http://localhost:9001`
- **Memgraph Bolt / Lab**: `bolt://localhost:7687` / `http://localhost:3000`
- **Mosquitto MQTT Broker**: `localhost:1883`

### Documentation & Release Notes

- **Documentation Hub**: [docs/README.md](docs/README.md)
- **PMDL v0.3.0 Integration Analysis**: [docs/analysis/compatibility_with_pmdl.md](docs/analysis/compatibility_with_pmdl.md)
- **Changelog**: [CHANGELOG.md](CHANGELOG.md)
