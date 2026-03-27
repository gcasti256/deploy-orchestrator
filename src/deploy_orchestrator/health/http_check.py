"""HTTP health check and shared HealthResult dataclass."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import httpx


@dataclass
class HealthResult:
    """Result of a single health check execution."""

    healthy: bool
    message: str
    response_time: float
    details: dict[str, Any] = field(default_factory=dict)


class HttpHealthCheck:
    """Health check that makes an HTTP request and validates the response."""

    def __init__(
        self,
        url: str,
        expected_status: int = 200,
        expected_body: str | None = None,
        method: str = "GET",
        timeout: float = 5.0,
        headers: dict[str, str] | None = None,
    ) -> None:
        self.url = url
        self.expected_status = expected_status
        self.expected_body = expected_body
        self.method = method
        self.timeout = timeout
        self.headers = headers or {}
        self.name = f"http:{url}"

    async def check(self) -> HealthResult:
        """Perform the HTTP health check."""
        start = time.monotonic()
        try:
            async with httpx.AsyncClient() as client:
                response = await client.request(
                    self.method,
                    self.url,
                    headers=self.headers,
                    timeout=self.timeout,
                )
            elapsed = time.monotonic() - start

            details: dict[str, Any] = {
                "status_code": response.status_code,
                "url": self.url,
                "method": self.method,
            }

            # Check status code
            if response.status_code != self.expected_status:
                return HealthResult(
                    healthy=False,
                    message=(f"Expected status {self.expected_status}, got {response.status_code}"),
                    response_time=elapsed,
                    details=details,
                )

            # Check body content if expected
            if self.expected_body is not None:
                body = response.text
                details["body_length"] = len(body)
                if self.expected_body not in body:
                    return HealthResult(
                        healthy=False,
                        message="Response body does not contain expected text",
                        response_time=elapsed,
                        details=details,
                    )

            return HealthResult(
                healthy=True,
                message=f"HTTP {self.method} {self.url} returned {response.status_code}",
                response_time=elapsed,
                details=details,
            )

        except httpx.TimeoutException:
            elapsed = time.monotonic() - start
            return HealthResult(
                healthy=False,
                message=f"Request timed out after {self.timeout}s",
                response_time=elapsed,
                details={"url": self.url, "error": "timeout"},
            )
        except httpx.ConnectError as exc:
            elapsed = time.monotonic() - start
            return HealthResult(
                healthy=False,
                message=f"Connection failed: {exc}",
                response_time=elapsed,
                details={"url": self.url, "error": "connection_error"},
            )
        except Exception as exc:
            elapsed = time.monotonic() - start
            return HealthResult(
                healthy=False,
                message=f"Unexpected error: {exc}",
                response_time=elapsed,
                details={"url": self.url, "error": str(type(exc).__name__)},
            )
