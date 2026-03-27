"""Click CLI for deploy-orchestrator — deploy, rollback, status, secrets, and more."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from deploy_orchestrator.config import get_config
from deploy_orchestrator.core.manifest import DeploymentManifest

console = Console()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _load_db():
    """Create a DeploymentDB from the global config path."""
    from deploy_orchestrator.db import DeploymentDB

    cfg = get_config()
    return DeploymentDB(cfg.db_path)


def _load_manifest(manifest_path: str | None) -> DeploymentManifest:
    """Parse a deployment manifest from a file path.

    Falls back to ``deploy.yaml`` in the current directory when no explicit
    path is given.
    """
    from deploy_orchestrator.core.manifest import parse_manifest

    path = Path(manifest_path) if manifest_path else Path("deploy.yaml")
    if not path.exists():
        click.echo(f"Error: Manifest file not found: {path}", err=True)
        sys.exit(1)
    return parse_manifest(path)


def _get_vault(env: str | None = None):
    """Build a SecretVault from global config."""
    from deploy_orchestrator.secrets import SecretVault

    cfg = get_config()
    if not cfg.master_password:
        click.echo(
            "Error: DEPLOY_MASTER_PASSWORD environment variable"
            " is required for secrets management.",
            err=True,
        )
        sys.exit(1)
    return SecretVault(cfg.secrets_dir, cfg.master_password)


# ===========================================================================
# Top-level group
# ===========================================================================


@click.group()
def deploy() -> None:
    """Deploy Orchestrator — manage deployments, rollbacks, secrets, and more."""


# Alias for the entry point (pyproject.toml scripts section).
cli = deploy


# ===========================================================================
# deploy up
# ===========================================================================


@deploy.command()
@click.option("--env", required=True, help="Target environment (e.g. production, staging).")
@click.option(
    "--service", default=None, help="Deploy a single service instead of the full manifest."
)
@click.option(
    "--strategy",
    type=click.Choice(["rolling", "blue-green"], case_sensitive=False),
    default="rolling",
    help="Deployment strategy.",
)
@click.option(
    "--manifest",
    "manifest_path",
    default=None,
    help="Path to manifest YAML (default: deploy.yaml).",
)
def up(env: str, service: str | None, strategy: str, manifest_path: str | None) -> None:
    """Deploy services from a manifest."""
    from deploy_orchestrator.core.engine import DeploymentEngine

    manifest = _load_manifest(manifest_path)
    db = _load_db()

    if service:
        if service not in manifest.services:
            click.echo(f"Error: Service {service!r} not found in manifest.", err=True)
            sys.exit(1)
        console.print(
            f"[bold]Deploying service [cyan]{service}[/cyan]"
            f" to [yellow]{env}[/yellow] ({strategy})[/bold]"
        )
    else:
        console.print(
            f"[bold]Deploying [cyan]{manifest.name}[/cyan] v{manifest.version} "
            f"to [yellow]{env}[/yellow] ({strategy})[/bold]"
        )

    engine = DeploymentEngine(
        manifest=manifest,
        environment=env,
        strategy=strategy,
        db=db,
    )

    try:
        state = asyncio.run(engine.deploy())
    except Exception as exc:
        click.echo(f"Error: Deployment failed — {exc}", err=True)
        sys.exit(1)

    # Display results
    table = Table(title="Deployment Results")
    table.add_column("Service", style="cyan")
    table.add_column("Status", style="bold")
    table.add_column("Version")

    summary = state.summary()
    for svc_name, svc_info in summary.get("services", {}).items():
        status = svc_info["status"]
        style = "green" if status == "healthy" else "red"
        table.add_row(svc_name, f"[{style}]{status}[/{style}]", svc_info.get("version", ""))

    console.print(table)
    console.print(f"\nDeployment ID: [bold]{state.deployment_id}[/bold]")
    console.print(f"Overall status: [bold]{summary['status']}[/bold]")

    if summary["status"] != "healthy":
        sys.exit(1)


# ===========================================================================
# deploy rollback
# ===========================================================================


@deploy.command()
@click.option("--to", "target_version", required=True, help="Version string to roll back to.")
@click.option("--env", default=None, help="Target environment (defaults to config).")
def rollback(target_version: str, env: str | None) -> None:
    """Roll back to a previous deployment version."""
    from deploy_orchestrator.deployment.rollback import RollbackManager

    cfg = get_config()
    environment = env or cfg.env
    db = _load_db()
    manager = RollbackManager(db)

    # Find the most recent active deployment in this environment.
    deployments = db.list_deployments(environment=environment, limit=1)
    if not deployments:
        click.echo(f"Error: No deployments found in environment {environment!r}.", err=True)
        sys.exit(1)

    current = deployments[0]
    console.print(
        f"[bold]Rolling back deployment [cyan]{current['id'][:12]}...[/cyan] "
        f"from v{current['version']} to v{target_version} in [yellow]{environment}[/yellow][/bold]"
    )

    result = asyncio.run(manager.rollback(current["id"], target_version))

    if result.success:
        console.print(f"[green]Rollback successful[/green] ({result.duration:.2f}s)")
        console.print(f"  From: v{result.from_version}")
        console.print(f"  To:   v{result.to_version}")
    else:
        console.print(f"[red]Rollback failed[/red]: {result.error}")
        sys.exit(1)


# ===========================================================================
# deploy status
# ===========================================================================


@deploy.command()
@click.option("--env", required=True, help="Environment to query.")
def status(env: str) -> None:
    """Show current deployment status for all services."""
    from deploy_orchestrator.monitoring.history import DeploymentHistory

    db = _load_db()
    history = DeploymentHistory(db)
    service_map = history.get_service_status(env)

    if not service_map:
        click.echo(f"No services found in environment {env!r}.")
        return

    table = Table(title=f"Service Status — {env}")
    table.add_column("Service", style="cyan")
    table.add_column("Status", style="bold")
    table.add_column("Version")
    table.add_column("Deployed At")

    for name, info in sorted(service_map.items()):
        svc_status = info["status"]
        style = (
            "green" if svc_status == "healthy" else "red" if svc_status == "failed" else "yellow"
        )
        table.add_row(
            name,
            f"[{style}]{svc_status}[/{style}]",
            info.get("version", ""),
            info.get("deployed_at", "") or "",
        )

    console.print(table)


# ===========================================================================
# deploy history
# ===========================================================================


@deploy.command()
@click.option("--env", default=None, help="Filter by environment.")
@click.option("--limit", default=10, type=int, help="Number of records to show.")
def history(env: str | None, limit: int) -> None:
    """Show deployment history."""
    from deploy_orchestrator.monitoring.history import DeploymentHistory

    db = _load_db()
    hist = DeploymentHistory(db)
    records = hist.get_recent(limit=limit, environment=env)

    if not records:
        click.echo("No deployment history found.")
        return

    table = Table(title="Deployment History")
    table.add_column("ID", style="dim", max_width=12)
    table.add_column("Name", style="cyan")
    table.add_column("Version")
    table.add_column("Environment", style="yellow")
    table.add_column("Strategy")
    table.add_column("Status", style="bold")
    table.add_column("Created At")

    for record in records:
        dep_status = record["status"]
        style = (
            "green" if dep_status == "healthy" else "red" if dep_status == "failed" else "yellow"
        )
        table.add_row(
            record["id"][:12] + "...",
            record["name"],
            record["version"],
            record["environment"],
            record["strategy"],
            f"[{style}]{dep_status}[/{style}]",
            record.get("created_at", ""),
        )

    console.print(table)


# ===========================================================================
# deploy secrets (subgroup)
# ===========================================================================


@deploy.group()
def secrets() -> None:
    """Manage encrypted secrets."""


@secrets.command("set")
@click.argument("key_value")
@click.option("--env", default="default", help="Environment scope.")
def secrets_set(key_value: str, env: str) -> None:
    """Set a secret (format: KEY=value)."""
    if "=" not in key_value:
        click.echo("Error: Expected format KEY=value.", err=True)
        sys.exit(1)

    key, value = key_value.split("=", 1)
    vault = _get_vault()
    vault.set(key, value, environment=env)
    console.print(
        f"[green]Secret [bold]{key}[/bold] set in environment [yellow]{env}[/yellow].[/green]"
    )


@secrets.command("list")
@click.option("--env", default="default", help="Environment scope.")
def secrets_list(env: str) -> None:
    """List secret keys for an environment."""
    vault = _get_vault()
    keys = vault.list_keys(environment=env)

    if not keys:
        click.echo(f"No secrets found in environment {env!r}.")
        return

    table = Table(title=f"Secrets — {env}")
    table.add_column("Key", style="cyan")

    for key in keys:
        table.add_row(key)

    console.print(table)


@secrets.command("get")
@click.argument("key")
@click.option("--env", default="default", help="Environment scope.")
def secrets_get(key: str, env: str) -> None:
    """Get a secret value."""
    vault = _get_vault()
    try:
        value = vault.get(key, environment=env)
    except KeyError:
        click.echo(f"Error: Secret {key!r} not found in environment {env!r}.", err=True)
        sys.exit(1)
    console.print(value)


# ===========================================================================
# deploy compose (subgroup)
# ===========================================================================


@deploy.group()
def compose() -> None:
    """Docker Compose generation."""


@compose.command("generate")
@click.option("--env", default=None, help="Target environment for overrides.")
@click.option(
    "-o", "--output", "output_path", default="docker-compose.yml", help="Output file path."
)
@click.option(
    "--manifest",
    "manifest_path",
    default=None,
    help="Path to manifest YAML (default: deploy.yaml).",
)
def compose_generate(env: str | None, output_path: str, manifest_path: str | None) -> None:
    """Generate a Docker Compose file from the deployment manifest."""
    from deploy_orchestrator.compose.generator import ComposeGenerator

    manifest = _load_manifest(manifest_path)
    generator = ComposeGenerator(manifest=manifest, environment=env)

    out = Path(output_path)
    generator.write(out)
    console.print(f"[green]Compose file written to [bold]{out}[/bold][/green]")


# ===========================================================================
# deploy health (subgroup)
# ===========================================================================


@deploy.group()
def health() -> None:
    """Health check operations."""


@health.command("check")
@click.option("--env", required=True, help="Target environment.")
@click.option("--service", default=None, help="Check a specific service only.")
def health_check(env: str, service: str | None) -> None:
    """Run health checks against deployed services."""
    from deploy_orchestrator.health import (
        CommandHealthCheck,
        HealthChecker,
        HttpHealthCheck,
        TcpHealthCheck,
    )

    manifest = _load_manifest(None)
    checks = []

    for svc_name, svc_def in manifest.services.items():
        if service and svc_name != service:
            continue
        if not svc_def.health_check:
            continue

        hc = svc_def.health_check
        if hc.type == "http":
            checks.append(
                HttpHealthCheck(
                    url=f"http://localhost:{hc.port}{hc.path}",
                    timeout=5.0,
                )
            )
        elif hc.type == "tcp":
            checks.append(
                TcpHealthCheck(
                    host="localhost",
                    port=hc.port,
                    timeout=5.0,
                )
            )
        elif hc.type == "command":
            checks.append(
                CommandHealthCheck(
                    command=hc.command,
                    timeout=5.0,
                )
            )

    if not checks:
        click.echo("No health checks configured for the selected services.")
        return

    checker = HealthChecker(checks=checks)
    report = asyncio.run(checker.run())

    table = Table(title=f"Health Check Results — {env}")
    table.add_column("Service", style="cyan")
    table.add_column("Status", style="bold")
    table.add_column("Details")

    for name, result in report.results.items():
        if result.healthy:
            table.add_row(name, "[green]healthy[/green]", result.message or "")
        else:
            table.add_row(name, "[red]unhealthy[/red]", result.message or "")

    console.print(table)
    console.print(
        f"\nOverall: {'[green]healthy[/green]' if report.healthy else '[red]unhealthy[/red]'}"
    )
    console.print(f"Duration: {report.duration:.2f}s")

    if not report.healthy:
        sys.exit(1)


# ===========================================================================
# deploy serve
# ===========================================================================


@deploy.command()
@click.option("--port", default=8000, type=int, help="Port to listen on.")
def serve(port: int) -> None:
    """Start the monitoring API server."""
    try:
        import uvicorn
    except ImportError:
        click.echo(
            "Error: uvicorn is required to run the API server."
            " Install it with: pip install uvicorn",
            err=True,
        )
        sys.exit(1)

    from deploy_orchestrator.monitoring.app import create_app

    console.print(f"[bold]Starting monitoring API on port [cyan]{port}[/cyan][/bold]")
    app = create_app()
    uvicorn.run(app, host="0.0.0.0", port=port)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    deploy()
