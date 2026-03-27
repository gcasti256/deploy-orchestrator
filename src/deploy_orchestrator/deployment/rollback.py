"""Rollback management — revert to a previous successful deployment."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from deploy_orchestrator.db import DeploymentDB

logger = logging.getLogger(__name__)


@dataclass
class RollbackResult:
    """Outcome of a rollback operation."""

    success: bool
    from_version: str
    to_version: str
    duration: float
    error: str | None = None


class RollbackManager:
    """Manage rollbacks to previous successful deployments.

    The manager queries the :class:`DeploymentDB` for past deployments and
    orchestrates the transition back to a chosen version, updating deployment
    records and emitting audit events along the way.
    """

    def __init__(self, db: DeploymentDB) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def get_rollback_targets(
        self,
        environment: str,
        limit: int = 10,
    ) -> list[dict]:
        """Return previous successful deployments eligible for rollback.

        Args:
            environment: Target environment to search in.
            limit: Maximum number of records to return.

        Returns:
            A list of deployment dicts ordered by completion time descending.
        """
        all_deployments = self.db.list_deployments(environment=environment, limit=limit * 2)
        targets = [d for d in all_deployments if d.get("status") == "healthy"]
        return targets[:limit]

    async def rollback(
        self,
        deployment_id: str,
        target_version: str,
    ) -> RollbackResult:
        """Roll back an active deployment to *target_version*.

        This marks the current deployment as ``rolled_back`` in the database
        and records audit events for traceability.

        Args:
            deployment_id: The ID of the deployment to roll back.
            target_version: The version string to revert to.

        Returns:
            A :class:`RollbackResult` describing the outcome.
        """
        start = time.monotonic()

        try:
            current = self.db.get_deployment(deployment_id)
        except ValueError as exc:
            return RollbackResult(
                success=False,
                from_version="unknown",
                to_version=target_version,
                duration=time.monotonic() - start,
                error=str(exc),
            )

        from_version = current["version"]
        logger.info(
            "Rolling back deployment %s from version %s to %s",
            deployment_id,
            from_version,
            target_version,
        )

        try:
            # Mark the current deployment as rolled back
            self.db.update_deployment_status(deployment_id, "rolled_back")
            self.db.add_event(
                deployment_id=deployment_id,
                event_type="rollback_started",
                message=f"Rollback initiated: {from_version} -> {target_version}",
                metadata={
                    "from_version": from_version,
                    "to_version": target_version,
                },
            )

            # In a real system this would re-deploy the target version's
            # artifacts, update load-balancer rules, etc.  Here we record
            # the intent and log the completion event.
            self.db.add_event(
                deployment_id=deployment_id,
                event_type="rollback_completed",
                message=f"Successfully rolled back to version {target_version}",
                metadata={
                    "from_version": from_version,
                    "to_version": target_version,
                },
            )

            duration = time.monotonic() - start
            logger.info("Rollback complete for deployment %s in %.2fs", deployment_id, duration)
            return RollbackResult(
                success=True,
                from_version=from_version,
                to_version=target_version,
                duration=duration,
            )

        except Exception as exc:
            duration = time.monotonic() - start
            error_msg = f"Rollback failed: {exc}"
            logger.exception(error_msg)

            # Best-effort: record the failure event
            try:
                self.db.add_event(
                    deployment_id=deployment_id,
                    event_type="rollback_failed",
                    message=error_msg,
                    metadata={
                        "from_version": from_version,
                        "to_version": target_version,
                    },
                )
            except Exception:
                logger.exception("Failed to record rollback failure event")

            return RollbackResult(
                success=False,
                from_version=from_version,
                to_version=target_version,
                duration=duration,
                error=error_msg,
            )
