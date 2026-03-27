"""Deployment execution engine — orchestrates services in dependency order."""

from __future__ import annotations

import asyncio
import logging
from uuid import uuid4

from deploy_orchestrator.core.hooks import Hook, HookRunner, HookType
from deploy_orchestrator.core.manifest import DeploymentManifest
from deploy_orchestrator.core.state import DeploymentState, DeploymentStatus
from deploy_orchestrator.db import DeploymentDB

logger = logging.getLogger(__name__)


class DeploymentEngine:
    """Orchestrates a full deployment run from manifest to completion.

    Resolves service dependency order, executes lifecycle hooks, and
    deploys services using the configured strategy.
    """

    def __init__(
        self,
        manifest: DeploymentManifest,
        environment: str,
        strategy: str = "rolling",
        db: DeploymentDB | None = None,
    ) -> None:
        self.manifest = manifest
        self.environment = environment
        self.strategy = strategy
        self.db = db

    def resolve_order(self) -> list[str]:
        """Topologically sort services based on ``depends_on`` edges.

        Returns:
            Service names in deployment order (dependencies first).

        Raises:
            ValueError: If a circular dependency is detected or a dependency
                references an unknown service.
        """
        services = self.manifest.services

        # Validate that all depends_on targets actually exist.
        for name, defn in services.items():
            for dep in defn.depends_on:
                if dep not in services:
                    raise ValueError(
                        f"Service {name!r} depends on {dep!r},"
                        " which is not defined in the manifest."
                    )

        # Kahn's algorithm for topological sort.
        in_degree: dict[str, int] = {name: 0 for name in services}
        dependents: dict[str, list[str]] = {name: [] for name in services}

        for name, defn in services.items():
            for dep in defn.depends_on:
                dependents[dep].append(name)
                in_degree[name] += 1

        queue = [name for name, degree in in_degree.items() if degree == 0]
        queue.sort()  # Deterministic ordering among peers.
        order: list[str] = []

        while queue:
            current = queue.pop(0)
            order.append(current)
            for dependent in sorted(dependents[current]):
                in_degree[dependent] -= 1
                if in_degree[dependent] == 0:
                    queue.append(dependent)
            queue.sort()

        if len(order) != len(services):
            deployed = set(order)
            remaining = set(services) - deployed
            raise ValueError(f"Circular dependency detected among services: {remaining}")

        return order

    async def deploy(self) -> DeploymentState:
        """Execute the full deployment lifecycle.

        1. Generate deployment ID and create DB record.
        2. Run pre-deploy hooks.
        3. Deploy services in topological order.
        4. Run post-deploy hooks.
        5. Finalise deployment state.

        Returns:
            The final DeploymentState for this run.
        """
        deployment_id = str(uuid4())
        service_names = list(self.manifest.services.keys())
        state = DeploymentState(deployment_id=deployment_id, service_names=service_names)

        # Persist initial record.
        if self.db:
            self.db.create_deployment(
                deployment_id=deployment_id,
                name=self.manifest.name,
                version=self.manifest.version,
                environment=self.environment,
                strategy=self.strategy,
                services=service_names,
            )

        logger.info(
            "Starting deployment %s (%s v%s) [env=%s, strategy=%s]",
            deployment_id,
            self.manifest.name,
            self.manifest.version,
            self.environment,
            self.strategy,
        )

        # -- Pre-deploy hooks --------------------------------------------------
        pre_hooks = self._build_hooks(HookType.PRE_DEPLOY)
        if pre_hooks:
            runner = HookRunner(pre_hooks)
            results = runner.run_all()
            if any(not r.success for r in results):
                failed = next(r for r in results if not r.success)
                state.mark_failed(f"Pre-deploy hook failed: {failed.output}")
                self._persist_state(state)
                return state

        # -- Deploy services in order ------------------------------------------
        try:
            order = self.resolve_order()
        except ValueError as exc:
            state.mark_failed(str(exc))
            self._persist_state(state)
            return state

        for name in order:
            defn = self.manifest.services[name]
            state.start_service(name, version=self.manifest.version)
            self._persist_state(state)

            try:
                await self._deploy_service(name, defn)
                state.complete_service(name)
            except Exception as exc:
                logger.error("Service %s failed: %s", name, exc)
                state.fail_service(name, str(exc))
                state.mark_failed(f"Service {name!r} failed: {exc}")
                self._persist_state(state)
                return state

            self._persist_state(state)

        # -- Post-deploy hooks -------------------------------------------------
        post_hooks = self._build_hooks(HookType.POST_DEPLOY)
        if post_hooks:
            runner = HookRunner(post_hooks)
            results = runner.run_all()
            if any(not r.success for r in results):
                failed = next(r for r in results if not r.success)
                state.mark_failed(f"Post-deploy hook failed: {failed.output}")
                self._persist_state(state)
                return state

        # -- Finalise ----------------------------------------------------------
        if state.all_healthy:
            state.mark_healthy()
        else:
            state.mark_failed("Not all services reached healthy status.")

        self._persist_state(state)
        logger.info("Deployment %s completed: %s", deployment_id, state.status.value)
        return state

    async def _deploy_service(self, name: str, definition: object) -> None:
        """Deploy a single service.

        This default implementation simulates a brief deployment. Subclass
        and override this method to integrate with a real container runtime.
        """
        logger.info("Deploying service %s (strategy=%s)", name, self.strategy)
        await asyncio.sleep(0.01)  # Simulate work.

    # -- Internal helpers ------------------------------------------------------

    def _build_hooks(self, hook_type: HookType) -> list[Hook]:
        """Extract Hook instances for the given phase from the manifest."""
        if not self.manifest.hooks:
            return []
        key = hook_type.value  # "pre_deploy" or "post_deploy"
        configs = self.manifest.hooks.get(key, [])
        return [Hook(command=cfg.run, service=cfg.service, hook_type=hook_type) for cfg in configs]

    def _persist_state(self, state: DeploymentState) -> None:
        """Persist current state to the database if available."""
        if self.db:
            error = None
            if state.status == DeploymentStatus.FAILED:
                summary = state.summary()
                for svc in summary.get("services", {}).values():
                    if svc.get("error"):
                        error = svc["error"]
                        break
            self.db.update_deployment_status(
                deployment_id=state.deployment_id,
                status=state.status.value,
                error=error,
            )
