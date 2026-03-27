"""Health check orchestrator with retry logic and exponential backoff."""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, Protocol

from deploy_orchestrator.health.http_check import HealthResult


class _Check(Protocol):
    """Protocol for any object with an async check() method and a name."""

    name: str

    async def check(self) -> HealthResult: ...


@dataclass
class HealthReport:
    """Aggregate report from running all health checks."""

    healthy: bool
    results: dict[str, HealthResult] = field(default_factory=dict)
    duration: float = 0.0


class HealthChecker:
    """Runs a collection of health checks with retry and backoff."""

    def __init__(
        self,
        checks: list[Any],
        retries: int = 3,
        interval: float = 10.0,
        backoff: float = 1.5,
    ) -> None:
        self.checks: list[_Check] = checks
        self.retries = retries
        self.interval = interval
        self.backoff = backoff

    async def run(self) -> HealthReport:
        """Run all checks concurrently with retry logic.

        Returns a HealthReport indicating overall health and per-check results.
        """
        start = time.monotonic()

        tasks = [
            self.run_single(check, self.retries, self.interval, self.backoff)
            for check in self.checks
        ]
        results_list = await asyncio.gather(*tasks)

        results: dict[str, HealthResult] = {}
        all_healthy = True
        for check, result in zip(self.checks, results_list):
            results[check.name] = result
            if not result.healthy:
                all_healthy = False

        duration = time.monotonic() - start

        return HealthReport(
            healthy=all_healthy,
            results=results,
            duration=duration,
        )

    @staticmethod
    async def run_single(
        check: _Check,
        retries: int,
        interval: float,
        backoff: float,
    ) -> HealthResult:
        """Run a single check with retries and exponential backoff.

        Returns the result of the first successful check, or the last
        failure if all retries are exhausted.
        """
        last_result: HealthResult | None = None
        wait = interval

        for attempt in range(retries):
            result = await check.check()
            if result.healthy:
                return result
            last_result = result

            # Don't sleep after the last attempt
            if attempt < retries - 1:
                await asyncio.sleep(wait)
                wait *= backoff

        # All retries exhausted — return last failure.
        # last_result is always set because retries >= 1.
        return last_result  # type: ignore[return-value]
