"""Basic deployment example — deploy all services from a manifest."""

import asyncio

from deploy_orchestrator.core.engine import DeploymentEngine
from deploy_orchestrator.core.manifest import parse_manifest
from deploy_orchestrator.db import DeploymentDB


async def main() -> None:
    manifest = parse_manifest("examples/sample_manifest.yaml")
    db = DeploymentDB("deployments.db")

    engine = DeploymentEngine(
        manifest=manifest,
        environment="staging",
        strategy="rolling",
        db=db,
    )

    print(f"Deploying {manifest.name} v{manifest.version} to staging...")
    print(f"Service order: {engine.resolve_order()}")

    state = await engine.deploy()

    print(f"\nDeployment {state.deployment_id}")
    print(f"Status: {state.status.value}")
    for name, info in state.summary()["services"].items():
        print(f"  {name}: {info['status']}")

    db.close()


if __name__ == "__main__":
    asyncio.run(main())
