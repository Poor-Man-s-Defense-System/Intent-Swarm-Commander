"""Shared async HTTP client for PMDL v0.3 control-plane orchestration.

Implements single-path, fail-fast communication with PMDL's REST API gateway
(Retention TTL v0.2.0 and Pipeline Resource Limits v0.3.0) with zero silent
fallbacks or conditional imports.
"""

from __future__ import annotations

import os
import re
from typing import Any, Literal

import httpx

StorageTier = Literal["BRONZE", "SILVER", "GOLD"]
_IDENTIFIER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def validate_safe_identifier(value: str, field_name: str = "identifier") -> str:
    """Validate project_id, dataset_id, or pipeline_id against path traversal and injection."""
    cleaned = value.strip()
    if not cleaned or ".." in cleaned or not _IDENTIFIER_RE.match(cleaned):
        raise ValueError(
            f"Invalid {field_name}: '{value}'. Must match ^[A-Za-z0-9][A-Za-z0-9._-]{{0,127}}$."
        )
    return cleaned


class PmdlControlPlaneError(Exception):
    """Base exception for PMDL control-plane interactions."""


class PmdlUnavailableError(PmdlControlPlaneError):
    """Raised immediately when PMDL control-plane is unreachable or returns 5xx."""


class PmdlValidationError(PmdlControlPlaneError):
    """Raised when PMDL rejects a request with HTTP 400 or 422."""


class PmdlPermissionError(PmdlControlPlaneError):
    """Raised when PMDL rejects a request with HTTP 401 or 403."""


class PmdlNotFoundError(PmdlControlPlaneError):
    """Raised when PMDL returns HTTP 404."""


class PmdlConflictError(PmdlControlPlaneError):
    """Raised when PMDL returns HTTP 409 (e.g., restoring a PURGED dataset)."""


def _extract_error_detail(response: httpx.Response) -> str:
    try:
        payload = response.json()
        if isinstance(payload, dict):
            detail = payload.get("detail") or payload.get("error") or payload.get("message")
            if detail:
                return str(detail)
    except ValueError:
        pass
    text = response.text.strip()
    return text or f"PMDL returned HTTP {response.status_code}"


class PmdlControlPlaneClient:
    """Async HTTP client targeting PMDL's FastAPI control-plane gateway."""

    def __init__(
        self,
        base_url: str | None = None,
        api_token: str | None = None,
        timeout_seconds: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        resolved_url = (base_url or os.getenv("PMDL_API_URL", "http://pmdl_api:8000")).rstrip("/")
        self.base_url = resolved_url
        self.api_token = api_token if api_token is not None else os.getenv("PMDL_API_TOKEN", "").strip()
        self.timeout_seconds = timeout_seconds
        self._client = httpx.AsyncClient(
            base_url=self.base_url,
            timeout=httpx.Timeout(self.timeout_seconds),
            transport=transport,
        )

    def _build_headers(self, actor_id: str | None = None) -> dict[str, str]:
        headers: dict[str, str] = {"Accept": "application/json"}
        if self.api_token:
            headers["Authorization"] = f"Bearer {self.api_token}"
        if actor_id:
            headers["X-ISC-Actor"] = actor_id
        return headers

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        actor_id: str | None = None,
    ) -> Any:
        """Execute an authenticated control-plane request with strict fail-fast error mapping."""
        try:
            response = await self._client.request(
                method=method,
                url=path,
                params=params,
                json=json_body,
                headers=self._build_headers(actor_id=actor_id),
            )
        except httpx.HTTPError as exc:
            raise PmdlUnavailableError(
                f"PMDL control-plane unreachable at {self.base_url}{path}: {exc}"
            ) from exc

        status = response.status_code
        if status >= 500:
            raise PmdlUnavailableError(
                f"PMDL control-plane error ({status}) at {path}: {_extract_error_detail(response)}"
            )
        if status in (400, 422):
            raise PmdlValidationError(_extract_error_detail(response))
        if status in (401, 403):
            raise PmdlPermissionError(_extract_error_detail(response))
        if status == 404:
            raise PmdlNotFoundError(_extract_error_detail(response))
        if status == 409:
            raise PmdlConflictError(_extract_error_detail(response))
        if status >= 400:
            raise PmdlControlPlaneError(f"Unexpected PMDL HTTP {status}: {_extract_error_detail(response)}")

        if not response.content:
            return None
        return response.json()

    async def health(self) -> dict[str, Any]:
        """Query PMDL /health endpoint."""
        result = await self.request("GET", "/health")
        if not isinstance(result, dict):
            raise PmdlUnavailableError("PMDL /health returned an invalid response payload.")
        return result

    async def close(self) -> None:
        """Close the underlying AsyncClient connection pool."""
        await self._client.aclose()
