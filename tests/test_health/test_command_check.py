"""Tests for deploy_orchestrator.health.command_check."""

import pytest

from deploy_orchestrator.health.command_check import CommandHealthCheck


@pytest.mark.asyncio
async def test_command_success():
    """A command that exits with code 0 produces a healthy result."""
    check = CommandHealthCheck(command="echo healthy")
    result = await check.check()

    assert result.healthy is True
    assert result.details["exit_code"] == 0
    assert "healthy" in result.details["stdout"]


@pytest.mark.asyncio
async def test_command_failure():
    """A command that exits non-zero produces an unhealthy result."""
    check = CommandHealthCheck(command="false")
    result = await check.check()

    assert result.healthy is False
    assert result.details["exit_code"] != 0


@pytest.mark.asyncio
async def test_command_custom_exit_code():
    """A command matching a custom expected_exit_code is considered healthy."""
    # `false` returns exit code 1 on all platforms
    check = CommandHealthCheck(command="false", expected_exit_code=1)
    result = await check.check()

    assert result.healthy is True
    assert result.details["exit_code"] == 1
