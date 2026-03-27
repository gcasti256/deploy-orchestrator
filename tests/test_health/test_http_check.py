"""Tests for deploy_orchestrator.health.http_check."""

import httpx
import pytest
import respx

from deploy_orchestrator.health.http_check import HttpHealthCheck


@pytest.mark.asyncio
async def test_http_check_healthy():
    """A 200 response from the target URL produces a healthy result."""
    with respx.mock:
        respx.get("http://localhost:8080/health").mock(return_value=httpx.Response(200, text="ok"))
        check = HttpHealthCheck(url="http://localhost:8080/health")
        result = await check.check()

    assert result.healthy is True
    assert result.response_time > 0
    assert result.details["status_code"] == 200


@pytest.mark.asyncio
async def test_http_check_wrong_status():
    """A 500 response when 200 is expected produces an unhealthy result."""
    with respx.mock:
        respx.get("http://localhost:8080/health").mock(
            return_value=httpx.Response(500, text="internal server error")
        )
        check = HttpHealthCheck(url="http://localhost:8080/health")
        result = await check.check()

    assert result.healthy is False
    assert "500" in result.message
    assert "status" in result.message.lower()


@pytest.mark.asyncio
async def test_http_check_body_match():
    """When expected_body is present in the response body the check is healthy."""
    with respx.mock:
        respx.get("http://localhost:8080/health").mock(
            return_value=httpx.Response(200, text="status: ok")
        )
        check = HttpHealthCheck(url="http://localhost:8080/health", expected_body="ok")
        result = await check.check()

    assert result.healthy is True


@pytest.mark.asyncio
async def test_http_check_body_mismatch():
    """When expected_body is absent from the response body the check is unhealthy."""
    with respx.mock:
        respx.get("http://localhost:8080/health").mock(
            return_value=httpx.Response(200, text="error")
        )
        check = HttpHealthCheck(url="http://localhost:8080/health", expected_body="ok")
        result = await check.check()

    assert result.healthy is False
    assert "body" in result.message.lower()


@pytest.mark.asyncio
async def test_http_check_connection_error():
    """A connection error produces an unhealthy result."""
    with respx.mock:
        respx.get("http://localhost:8080/health").mock(side_effect=httpx.ConnectError("refused"))
        check = HttpHealthCheck(url="http://localhost:8080/health")
        result = await check.check()

    assert result.healthy is False
    assert result.details.get("error") == "connection_error"
