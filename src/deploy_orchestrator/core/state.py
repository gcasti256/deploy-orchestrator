"""Deployment state tracking — overall deployment and per-service status."""

from __future__ import annotations

import enum
from dataclasses import dataclass
from datetime import UTC, datetime


class DeploymentStatus(enum.Enum):
    """Lifecycle status of a deployment or individual service."""

    PENDING = "pending"
    DEPLOYING = "deploying"
    HEALTHY = "healthy"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"


@dataclass
class ServiceState:
    """Tracks the runtime state of a single service within a deployment."""

    name: str
    status: DeploymentStatus = DeploymentStatus.PENDING
    version: str = ""
    started_at: datetime | None = None
    completed_at: datetime | None = None
    error: str | None = None


class DeploymentState:
    """Aggregate state tracker for a full deployment run.

    Maintains overall deployment status plus per-service states, providing
    convenience methods for lifecycle transitions and summary reporting.
    """

    def __init__(self, deployment_id: str, service_names: list[str]) -> None:
        self.deployment_id = deployment_id
        self.status = DeploymentStatus.PENDING
        self.started_at: datetime | None = None
        self.completed_at: datetime | None = None
        self._services: dict[str, ServiceState] = {
            name: ServiceState(name=name) for name in service_names
        }

    # -- Service lifecycle transitions -----------------------------------------

    def start_service(self, name: str, version: str = "") -> None:
        """Mark a service as deploying."""
        svc = self._get_service(name)
        svc.status = DeploymentStatus.DEPLOYING
        svc.version = version
        svc.started_at = _now()

        # Promote overall status on first service start.
        if self.status == DeploymentStatus.PENDING:
            self.status = DeploymentStatus.DEPLOYING
            self.started_at = _now()

    def complete_service(self, name: str) -> None:
        """Mark a service deployment as successfully completed (healthy)."""
        svc = self._get_service(name)
        svc.status = DeploymentStatus.HEALTHY
        svc.completed_at = _now()

    def fail_service(self, name: str, error: str) -> None:
        """Mark a service as failed with an error message."""
        svc = self._get_service(name)
        svc.status = DeploymentStatus.FAILED
        svc.completed_at = _now()
        svc.error = error

    # -- Overall deployment transitions ----------------------------------------

    def mark_healthy(self) -> None:
        """Mark the entire deployment as healthy."""
        self.status = DeploymentStatus.HEALTHY
        self.completed_at = _now()

    def mark_failed(self, error: str | None = None) -> None:
        """Mark the entire deployment as failed."""
        self.status = DeploymentStatus.FAILED
        self.completed_at = _now()

    def mark_rolled_back(self) -> None:
        """Mark the entire deployment as rolled back."""
        self.status = DeploymentStatus.ROLLED_BACK
        self.completed_at = _now()

    # -- Queries ---------------------------------------------------------------

    def get_service_state(self, name: str) -> ServiceState:
        """Return the state object for a named service."""
        return self._get_service(name)

    @property
    def is_complete(self) -> bool:
        """True when every service has reached a terminal status (healthy or failed)."""
        terminal = {DeploymentStatus.HEALTHY, DeploymentStatus.FAILED}
        return all(svc.status in terminal for svc in self._services.values())

    @property
    def all_healthy(self) -> bool:
        """True when every service is healthy."""
        return all(svc.status == DeploymentStatus.HEALTHY for svc in self._services.values())

    def summary(self) -> dict:
        """Return a serialisable summary of the deployment state."""
        return {
            "deployment_id": self.deployment_id,
            "status": self.status.value,
            "started_at": _iso(self.started_at),
            "completed_at": _iso(self.completed_at),
            "services": {
                name: {
                    "status": svc.status.value,
                    "version": svc.version,
                    "started_at": _iso(svc.started_at),
                    "completed_at": _iso(svc.completed_at),
                    "error": svc.error,
                }
                for name, svc in self._services.items()
            },
        }

    # -- Internal helpers ------------------------------------------------------

    def _get_service(self, name: str) -> ServiceState:
        try:
            return self._services[name]
        except KeyError:
            raise ValueError(f"Unknown service: {name!r}") from None


def _now() -> datetime:
    return datetime.now(UTC)


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None
