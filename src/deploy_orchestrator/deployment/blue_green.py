"""Blue-green deployment strategy with traffic switching and automatic rollback."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass

from deploy_orchestrator.core.manifest import DeploymentManifest

logger = logging.getLogger(__name__)


@dataclass
class DeployResult:
    """Outcome of a blue-green deployment attempt."""

    success: bool
    active_slot: str
    services_deployed: list[str]
    duration: float
    error: str | None = None


class BlueGreenDeployment:
    """Deploy new code to an inactive slot, health-check it, then switch traffic.

    The deployment maintains two identical environments ("blue" and "green").
    At any time one slot is live (serving traffic) and the other is idle.  A new
    release is deployed to the idle slot; if its health checks pass, traffic is
    switched over.  If health checks fail the idle slot is torn down and the
    live slot remains unchanged.
    """

    def __init__(
        self,
        manifest: DeploymentManifest,
        environment: str,
        health_timeout: float = 60.0,
    ) -> None:
        self.manifest = manifest
        self.environment = environment
        self.health_timeout = health_timeout
        self.active_slot: str = "blue"
        self.health_checker: Callable[[str], bool] | None = None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def deploy(self, services: list[str] | None = None) -> DeployResult:
        """Deploy the green version alongside the existing blue one.

        Args:
            services: Subset of services to deploy.  ``None`` means all
                services defined in the manifest.

        Returns:
            A :class:`DeployResult` describing the outcome.
        """
        start = time.monotonic()
        target_services = services or list(self.manifest.services.keys())
        inactive_slot = "green" if self.active_slot == "blue" else "blue"

        logger.info(
            "Starting blue-green deploy: active=%s, deploying to=%s, services=%s",
            self.active_slot,
            inactive_slot,
            target_services,
        )

        try:
            # Phase 1 — deploy to inactive slot
            for svc in target_services:
                logger.info("Deploying service %s to %s slot", svc, inactive_slot)
                # Simulate deployment work
                await asyncio.sleep(0)

            # Phase 2 — health-check the inactive slot
            unhealthy: list[str] = []
            for svc in target_services:
                healthy = await self._health_check_service(svc)
                if not healthy:
                    unhealthy.append(svc)

            if unhealthy:
                error_msg = (
                    f"Health checks failed for services on {inactive_slot} slot: "
                    f"{', '.join(unhealthy)}"
                )
                logger.error(error_msg)
                # Rollback: tear down the inactive slot, keep active as-is
                logger.info(
                    "Rolling back %s slot — keeping %s active", inactive_slot, self.active_slot
                )
                return DeployResult(
                    success=False,
                    active_slot=self.active_slot,
                    services_deployed=[],
                    duration=time.monotonic() - start,
                    error=error_msg,
                )

            # Phase 3 — switch traffic
            previous_slot = self.active_slot
            await self.switch_traffic(from_slot=previous_slot, to_slot=inactive_slot)
            self.active_slot = inactive_slot

            duration = time.monotonic() - start
            logger.info(
                "Blue-green deploy complete: switched %s -> %s in %.2fs",
                previous_slot,
                self.active_slot,
                duration,
            )
            return DeployResult(
                success=True,
                active_slot=self.active_slot,
                services_deployed=target_services,
                duration=duration,
            )

        except Exception as exc:
            duration = time.monotonic() - start
            error_msg = f"Blue-green deploy failed: {exc}"
            logger.exception(error_msg)
            return DeployResult(
                success=False,
                active_slot=self.active_slot,
                services_deployed=[],
                duration=duration,
                error=error_msg,
            )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _health_check_service(self, service_name: str) -> bool:
        """Run a health check against *service_name*.

        If a custom ``health_checker`` callable has been set on the instance it
        is called with the service name and its return value is used.  Otherwise
        the service is assumed healthy.
        """
        logger.debug(
            "Health-checking service %s (timeout=%.1fs)", service_name, self.health_timeout
        )

        if self.health_checker is not None:
            try:
                return self.health_checker(service_name)
            except Exception:
                logger.exception("Health checker raised for service %s", service_name)
                return False

        # Default: assume healthy
        return True

    async def switch_traffic(self, from_slot: str, to_slot: str) -> None:
        """Simulate switching live traffic from *from_slot* to *to_slot*."""
        logger.info("Switching traffic: %s -> %s", from_slot, to_slot)
        # In a real implementation this would update a load-balancer, DNS, or
        # service-mesh routing rules.  Here we just yield to the event loop.
        await asyncio.sleep(0)
