"""Pydantic v2 contracts for PMDL v0.3.0 Pipeline Resource Limits & OOM Observability."""

from __future__ import annotations

from datetime import datetime
import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from src.uservice.base.pmdl_client import StorageTier, validate_safe_identifier

PipelineStage = Literal["BRONZE_TO_SILVER", "SILVER_TO_GOLD", "CUSTOM"]
PipelineRunStatus = Literal["PENDING", "RUNNING", "SUCCESS", "FAILED"]
ResourceResolutionSource = Literal["run_override", "pipeline_default", "system_default"]

MIN_CPU_CORES = 0.1
MIN_MEMORY_BYTES = 64 * 1024 * 1024  # 64 MiB

_MEMORY_SIZE_RE = re.compile(r"^(\d+)(b|k|kb|m|mb|g|gb)$", re.IGNORECASE)
_UNIT_MULTIPLIERS = {
    "b": 1,
    "k": 1024,
    "kb": 1024,
    "m": 1024**2,
    "mb": 1024**2,
    "g": 1024**3,
    "gb": 1024**3,
}


def parse_memory_bytes(value: str) -> int:
    """Parse human-readable memory size string into exact bytes and enforce >= 64m floor."""
    cleaned = value.strip()
    match = _MEMORY_SIZE_RE.match(cleaned)
    if not match:
        raise ValueError(
            f"Invalid memory_limit '{value}'. Expected positive integer with unit suffix (b, k/kb, m/mb, g/gb)."
        )
    amount = int(match.group(1))
    unit = match.group(2).lower()
    total_bytes = amount * _UNIT_MULTIPLIERS[unit]
    if total_bytes < MIN_MEMORY_BYTES:
        raise ValueError(
            f"Requested memory limit '{value}' ({total_bytes} bytes) is below minimum operational floor of 64m."
        )
    return total_bytes


def _validate_cpu_floor(value: float | None) -> float | None:
    if value is None:
        return None
    if value < MIN_CPU_CORES:
        raise ValueError(
            f"Requested CPU limit {value} cores is below minimum operational floor of {MIN_CPU_CORES} cores."
        )
    return float(value)


def _validate_memory_floor(value: str | None) -> str | None:
    if value is None:
        return None
    parse_memory_bytes(value)
    return value.strip()


class PipelineCreateRequest(BaseModel):
    name: str
    description: str | None = None
    stage: PipelineStage = "BRONZE_TO_SILVER"
    script_content: str
    docker_image: str = "artemis-pipeline-runner:latest"
    default_cpu_limit: float | None = None
    default_memory_limit: str | None = None

    @field_validator("name")
    @classmethod
    def check_name(cls, v: str) -> str:
        return validate_safe_identifier(v, "name")

    @field_validator("default_cpu_limit")
    @classmethod
    def check_cpu(cls, v: float | None) -> float | None:
        return _validate_cpu_floor(v)

    @field_validator("default_memory_limit")
    @classmethod
    def check_memory(cls, v: str | None) -> str | None:
        return _validate_memory_floor(v)


class PipelineUpdateRequest(BaseModel):
    description: str | None = None
    script_content: str | None = None
    docker_image: str | None = None
    default_cpu_limit: float | None = None
    default_memory_limit: str | None = None

    @field_validator("default_cpu_limit")
    @classmethod
    def check_cpu(cls, v: float | None) -> float | None:
        return _validate_cpu_floor(v)

    @field_validator("default_memory_limit")
    @classmethod
    def check_memory(cls, v: str | None) -> str | None:
        return _validate_memory_floor(v)


class PipelineResponse(BaseModel):
    pipeline_id: str
    project_id: str
    name: str
    description: str | None = None
    stage: str
    docker_image: str
    default_cpu_limit: float | None = None
    default_memory_limit: str | None = None
    version: int = 1
    created_by: str = ""
    created_at: datetime | None = None
    updated_at: datetime | None = None


class PipelineRunTriggerRequest(BaseModel):
    input_datasets: list[str] = Field(default_factory=list)
    target_dataset: str
    target_tier: StorageTier = "SILVER"
    timeout_seconds: int = Field(default=300, ge=10, le=3600)
    cpu_limit: float | None = None
    memory_limit: str | None = None

    @field_validator("target_dataset")
    @classmethod
    def check_target_dataset(cls, v: str) -> str:
        return validate_safe_identifier(v, "target_dataset")

    @field_validator("cpu_limit")
    @classmethod
    def check_cpu(cls, v: float | None) -> float | None:
        return _validate_cpu_floor(v)

    @field_validator("memory_limit")
    @classmethod
    def check_memory(cls, v: str | None) -> str | None:
        return _validate_memory_floor(v)


class PipelineRunAllocationResponse(BaseModel):
    run_id: str
    project_id: str
    pipeline_id: str
    status: PipelineRunStatus
    stage: str
    target_tier: StorageTier
    target_dataset: str
    records_processed: int = 0
    duration_ms: int | None = None
    exit_code: int | None = None
    logs: str = ""
    effective_cpu_limit: float
    effective_memory_limit: str
    requested_cpu_limit: float | None = None
    requested_memory_limit: str | None = None
    resource_clamped: bool = False
    oom_killed: bool = False
    oom_diagnostic: str | None = None
    cpu_source: ResourceResolutionSource | None = None
    memory_source: ResourceResolutionSource | None = None
    details: dict[str, Any] = Field(default_factory=dict)
    started_at: datetime | None = None
    completed_at: datetime | None = None
