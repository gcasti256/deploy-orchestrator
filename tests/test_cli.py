"""Tests for the deploy-orchestrator CLI (Click commands)."""

from __future__ import annotations

import textwrap

import pytest
from click.testing import CliRunner

from deploy_orchestrator.cli import deploy

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture()
def runner():
    """Provide a Click CliRunner."""
    return CliRunner()


@pytest.fixture()
def cli_env(tmp_path, monkeypatch):
    """Set environment variables so the CLI can find its DB and secrets dir.

    Also resets the global config singleton so each test gets a fresh config
    derived from the patched environment.
    """
    db_path = tmp_path / "deployments.db"
    secrets_dir = tmp_path / "secrets"
    secrets_dir.mkdir()

    monkeypatch.setenv("DEPLOY_DB_PATH", str(db_path))
    monkeypatch.setenv("DEPLOY_SECRETS_DIR", str(secrets_dir))
    monkeypatch.setenv("DEPLOY_MASTER_PASSWORD", "test-master-password")
    monkeypatch.setenv("DEPLOY_ENV", "test")

    # Reset the cached config singleton so get_config() re-reads env vars.
    import deploy_orchestrator.config as cfg_mod

    monkeypatch.setattr(cfg_mod, "_config", None)

    return tmp_path


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


def test_cli_help(runner):
    """--help exits 0 and mentions the tool's purpose."""
    result = runner.invoke(deploy, ["--help"])
    assert result.exit_code == 0
    assert "deploy" in result.output.lower()


def test_cli_status(runner, cli_env):
    """'status' command runs without an unhandled exception."""
    result = runner.invoke(deploy, ["status", "--env", "test"])
    # The command may exit 0 (no services found) or print a message.
    # The key assertion is that it does not crash with a traceback.
    assert (
        result.exit_code == 0
        or result.exception is None
        or isinstance(result.exception, SystemExit)
    )
    # Ensure no unexpected Python traceback in output.
    assert "Traceback" not in result.output


def test_cli_history(runner, cli_env):
    """'history' command runs without an unhandled exception."""
    result = runner.invoke(deploy, ["history", "--env", "test"])
    assert (
        result.exit_code == 0
        or result.exception is None
        or isinstance(result.exception, SystemExit)
    )
    assert "Traceback" not in result.output


def test_cli_compose_generate(runner, cli_env):
    """'compose generate' reads a manifest and writes a Compose file."""
    manifest_content = textwrap.dedent("""\
        name: test-app
        version: "1.0.0"
        services:
          api:
            image: myregistry/api:1.0.0
            ports:
              - "8080:80"
          worker:
            image: myregistry/worker:1.0.0
    """)

    manifest_path = cli_env / "deploy.yaml"
    manifest_path.write_text(manifest_content)

    output_path = cli_env / "docker-compose.yml"

    result = runner.invoke(
        deploy,
        [
            "compose",
            "generate",
            "--manifest",
            str(manifest_path),
            "--env",
            "prod",
            "-o",
            str(output_path),
        ],
    )

    assert result.exit_code == 0, f"CLI failed: {result.output}"
    assert output_path.exists(), "Expected output file was not created"

    contents = output_path.read_text()
    assert "services" in contents


def test_cli_secrets_roundtrip(runner, cli_env):
    """Secrets set/list/get commands work together as a roundtrip."""
    # Set a secret
    result = runner.invoke(
        deploy,
        ["secrets", "set", "MY_KEY=my_value", "--env", "test"],
    )
    assert result.exit_code == 0, f"secrets set failed: {result.output}"

    # List secrets — output should contain the key name
    result = runner.invoke(
        deploy,
        ["secrets", "list", "--env", "test"],
    )
    assert result.exit_code == 0, f"secrets list failed: {result.output}"
    assert "MY_KEY" in result.output

    # Get secret — output should contain the value
    result = runner.invoke(
        deploy,
        ["secrets", "get", "MY_KEY", "--env", "test"],
    )
    assert result.exit_code == 0, f"secrets get failed: {result.output}"
    assert "my_value" in result.output
