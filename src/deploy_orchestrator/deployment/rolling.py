"""Rolling update deployment strategy — update instances one at a time."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass

from deploy_orchestrator.core.manifest import DeploymentManifest

logger = logging.getLogger(__name__)


@dataclass
class RollingResult:
    """Outcome of a rolling deployment attempt."""

    success: bool
    services_updated: dict[str, int]
    duration: float
    error: str | None = None


class RollingDeployment:
    """Update service instances one (or a few) at a time with health checks.

    For each service the deployment iterates over its instances, updating up to
    ``max_unavailable`` concurrently.  After each instance is updated a health
    check is performed; if the check fails the rollout stops immediately and
    reports the partial progress.
    """

    def __init__(
        self,
        manifest: DeploymentManifest,
        environment: str,
        max_unavailable: int = 1,
        health_timeout: float = 30.0,
    ) -> None:
        self.manifest = manifest
        self.environment = environment
        self.max_unavailable = max(1, max_unavailable)
        self.health_timeout = health_timeout

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def deploy(self, services: list[str] | None = None) -> RollingResult:
        """Perform a rolling update across the requested services.

        Args:
            services: Subset of services to update.  ``None`` means all
                services defined in the manifest.

        Returns:
            A :class:`RollingResult` summarising how many instances were
            updated per service.
        """
        start = time.monotonic()
        target_services = services or list(self.manifest.services.keys())
        services_updated: dict[str, int] = {}

        logger.info(
            "Starting rolling deploy: environment=%s, services=%s, max_unavailable=%d",
            self.environment,
            target_services,
            self.max_unavailable,
        )

        try:
            for svc_name in target_services:
                svc_def = self.manifest.services.get(svc_name)
                if svc_def is None:
                    error_msg = f"Service {svc_name!r} not found in manifest"
                    logger.error(error_msg)
                    return RollingResult(
                        success=False,
                        services_updated=services_updated,
                        duration=time.monotonic() - start,
                        error=error_msg,
                    )

                replica_count = svc_def.replicas
                updated_count = 0

                logger.info("Rolling update for service %s (%d replicas)", svc_name, replica_count)

                for instance in range(replica_count):
                    # Update one instance
                    update_ok = await self._update_instance(svc_name, instance)
                    if not update_ok:
                        error_msg = f"Failed to update instance {instance} of service {svc_name!r}"
                        logger.error(error_msg)
                        services_updated[svc_name] = updated_count
                        return RollingResult(
                            success=False,
                            services_updated=services_updated,
                            duration=time.monotonic() - start,
                            error=error_msg,
                        )

                    # Health-check after update
                    healthy = await self._health_check_instance(svc_name, instance)
                    if not healthy:
                        error_msg = (
                            f"Health check failed for instance {instance} of service "
                            f"{svc_name!r} after update"
                        )
                        logger.error(error_msg)
                        services_updated[svc_name] = updated_count
                        return RollingResult(
                            success=False,
                            services_updated=services_updated,
                            duration=time.monotonic() - start,
                            error=error_msg,
                        )

                    updated_count += 1
                    logger.debug(
                        "Instance %d/%d of %s updated and healthy",
                        updated_count,
                        replica_count,
                        svc_name,
                    )

                services_updated[svc_name] = updated_count

            duration = time.monotonic() - start
            logger.info("Rolling deploy complete in %.2fs: %s", duration, services_updated)
            return RollingResult(
                success=True,
                services_updated=services_updated,
                duration=duration,
            )

        except Exception as exc:
            duration = time.monotonic() - start
            error_msg = f"Rolling deploy failed: {exc}"
            logger.exception(error_msg)
            return RollingResult(
                success=False,
                services_updated=services_updated,
                duration=duration,
                error=error_msg,
            )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _update_instance(self, service: str, instance: int) -> bool:
        """Simulate updating a single instance of *service*.

        Returns ``True`` on success.  Override or monkey-patch in tests to
        inject failures.
        """
        logger.debug("Updating instance %d of service %s", instance, service)
        await asyncio.sleep(0)  # Yield to event loop; real work would happen here
        return True

    async def _health_check_instance(self, service: str, instance: int) -> bool:
        """Simulate a health check on a single instance.

        Returns ``True`` if the instance is healthy.  Override or monkey-patch
        in tests to inject failures.
        """
        logger.debug(
            "Health-checking instance %d of service %s (timeout=%.1fs)",
            instance,
            service,
            self.health_timeout,
        )
        await asyncio.sleep(0)
        return True
