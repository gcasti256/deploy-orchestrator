"""Tests for deploy_orchestrator.health.tcp_check."""

import asyncio

import pytest

from deploy_orchestrator.health.tcp_check import TcpHealthCheck


@pytest.mark.asyncio
async def test_tcp_check_success():
    """Connecting to a listening TCP server produces a healthy result."""
    server = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        check = TcpHealthCheck("127.0.0.1", port, timeout=2.0)
        result = await check.check()
        assert result.healthy is True
        assert result.response_time > 0
        assert result.details["port"] == port
    finally:
        server.close()
        await server.wait_closed()


@pytest.mark.asyncio
async def test_tcp_check_refused():
    """Connecting to a port with no listener produces an unhealthy result."""
    # Use a high random port that is extremely unlikely to be in use.
    # Bind briefly to find a free port, then close it so nothing is listening.
    temp_server = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", 0)
    port = temp_server.sockets[0].getsockname()[1]
    temp_server.close()
    await temp_server.wait_closed()

    check = TcpHealthCheck("127.0.0.1", port, timeout=2.0)
    result = await check.check()

    assert result.healthy is False
    assert "failed" in result.message.lower() or "timed out" in result.message.lower()
