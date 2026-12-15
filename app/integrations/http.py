"""Shared HTTP helpers for biller adapters."""

from collections.abc import Mapping
from typing import Any

import httpx

from app.integrations.base_adapter import (
    BillerAdapter,
    BillerIntegrationError,
    BillerProtocolError,
    BillerTimeoutError,
)


class HttpBillerAdapter(BillerAdapter):
    """Small HTTP helper that supports injected clients for deterministic tests."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 10.0,
        client: httpx.AsyncClient | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        if not base_url or not base_url.strip():
            raise ValueError("base_url must be a non-empty URL")
        if timeout <= 0:
            raise ValueError("timeout must be greater than zero")
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.client = client
        self.headers = dict(headers or {})

    async def request(
        self,
        method: str,
        path: str,
        *,
        json: Mapping[str, Any] | None = None,
        content: bytes | str | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> httpx.Response:
        request_headers = dict(self.headers)
        request_headers.update(headers or {})
        url = f"{self.base_url}/{path.lstrip('/')}"
        try:
            if self.client is not None:
                response = await self.client.request(
                    method,
                    url,
                    json=json,
                    content=content,
                    headers=request_headers,
                    timeout=self.timeout,
                )
            else:
                async with httpx.AsyncClient(timeout=self.timeout) as client:
                    response = await client.request(
                        method,
                        url,
                        json=json,
                        content=content,
                        headers=request_headers,
                    )
            response.raise_for_status()
            return response
        except httpx.TimeoutException as exc:
            raise BillerTimeoutError(
                f"Biller request timed out after {self.timeout:g} seconds"
            ) from exc
        except httpx.HTTPStatusError as exc:
            raise BillerIntegrationError(
                f"Biller returned HTTP {exc.response.status_code}"
            ) from exc
        except httpx.RequestError as exc:
            raise BillerIntegrationError(f"Could not reach biller: {exc}") from exc

    @staticmethod
    def parse_json(response: httpx.Response) -> Mapping[str, Any]:
        try:
            payload = response.json()
        except ValueError as exc:
            raise BillerProtocolError("Biller response was not valid JSON") from exc
        if not isinstance(payload, dict):
            raise BillerProtocolError("Biller JSON response must be an object")
        return payload
