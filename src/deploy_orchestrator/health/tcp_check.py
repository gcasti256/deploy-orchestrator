"""TCP port health check."""

from __future__ import annotations

import asyncio
import time

from deploy_orchestrator.health.http_check import HealthResult


class TcpHealthCheck:
    """Health check that verifies a TCP port is accepting connections."""

    def __init__(self, host: str, port: int, timeout: float = 5.0) -> None:
        if not 1 <= port <= 65535:
            raise ValueError(f"Port must be between 1 and 65535, got {port}")
        self.host = host
        self.port = port
        self.timeout = timeout
        self.name = f"tcp:{host}:{port}"

    async def check(self) -> HealthResult:
        """Attempt an asyncio TCP connection and measure response time."""
        start = time.monotonic()
        try:
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port),
                timeout=self.timeout,
            )
            elapsed = time.monotonic() - start
            writer.close()
            await writer.wait_closed()

            return HealthResult(
                healthy=True,
                message=f"TCP connection to {self.host}:{self.port} succeeded",
                response_time=elapsed,
                details={"host": self.host, "port": self.port},
            )
        except TimeoutError:
            elapsed = time.monotonic() - start
            return HealthResult(
                healthy=False,
                message=f"TCP connection to {self.host}:{self.port}"
                f" timed out after {self.timeout}s",
                response_time=elapsed,
                details={"host": self.host, "port": self.port, "error": "timeout"},
            )
        except OSError as exc:
            elapsed = time.monotonic() - start
            return HealthResult(
                healthy=False,
                message=f"TCP connection to {self.host}:{self.port} failed: {exc}",
                response_time=elapsed,
                details={
                    "host": self.host,
                    "port": self.port,
                    "error": str(exc),
                },
            )
