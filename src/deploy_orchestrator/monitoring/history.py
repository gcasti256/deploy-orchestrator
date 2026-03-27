"""Deployment history helper — query and aggregate deployment records."""

from __future__ import annotations

from typing import Any

from deploy_orchestrator.db import DeploymentDB


class DeploymentHistory:
    """High-level queries over the deployment database.

    Wraps :class:`DeploymentDB` to provide aggregated views such as recent
    deployments with events, full deployment detail, and per-service status
    summaries.
    """

    def __init__(self, db: DeploymentDB) -> None:
        self.db = db

    def get_recent(
        self,
        limit: int = 20,
        environment: str | None = None,
    ) -> list[dict[str, Any]]:
        """Return recent deployments with their events attached.

        Args:
            limit: Maximum number of deployments to return.
            environment: Optional environment filter.

        Returns:
            A list of deployment dicts, each enriched with an ``events`` key
            containing the ordered list of deployment events.
        """
        deployments = self.db.list_deployments(environment=environment, limit=limit)
        for deployment in deployments:
            deployment["events"] = self.db.get_events(deployment["id"])
        return deployments

    def get_detail(self, deployment_id: str) -> dict[str, Any]:
        """Return full deployment detail including all events.

        Args:
            deployment_id: The deployment ID to look up.

        Returns:
            A deployment dict enriched with an ``events`` key.

        Raises:
            ValueError: If the deployment ID does not exist.
        """
        deployment = self.db.get_deployment(deployment_id)
        deployment["events"] = self.db.get_events(deployment_id)
        return deployment

    def get_service_status(self, environment: str) -> dict[str, dict[str, Any]]:
        """Build a per-service status map for the given environment.

        For each service that has ever been deployed in *environment*, finds
        the most recent deployment referencing that service and reports its
        status.

        Args:
            environment: The environment to inspect.

        Returns:
            A mapping of service name to a dict containing ``deployment_id``,
            ``version``, ``status``, and ``deployed_at`` keys.
        """
        deployments = self.db.list_deployments(environment=environment, limit=100)
        service_map: dict[str, dict[str, Any]] = {}

        for deployment in deployments:
            services: list[str] = deployment.get("services", [])
            for service_name in services:
                if service_name in service_map:
                    # Already have a more recent record for this service.
                    continue
                service_map[service_name] = {
                    "deployment_id": deployment["id"],
                    "version": deployment["version"],
                    "status": deployment["status"],
                    "deployed_at": deployment.get("completed_at") or deployment.get("started_at"),
                }

        return service_map
