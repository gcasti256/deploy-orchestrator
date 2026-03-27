"""Blue-green deployment example — zero-downtime deployment with traffic switching."""

import asyncio

from deploy_orchestrator.core.manifest import parse_manifest
from deploy_orchestrator.deployment.blue_green import BlueGreenDeployment


async def main() -> None:
    manifest = parse_manifest("examples/sample_manifest.yaml")

    bg = BlueGreenDeployment(
        manifest=manifest,
        environment="production",
        health_timeout=30.0,
    )

    print(f"Current active slot: {bg.active_slot}")
    print(f"Deploying {manifest.name} v{manifest.version}...")

    result = await bg.deploy()

    if result.success:
        print(f"\nDeployment succeeded!")
        print(f"Active slot: {result.active_slot}")
        print(f"Services deployed: {', '.join(result.services_deployed)}")
        print(f"Duration: {result.duration:.2f}s")
    else:
        print(f"\nDeployment failed: {result.error}")
        print(f"Active slot unchanged: {result.active_slot}")


if __name__ == "__main__":
    asyncio.run(main())
