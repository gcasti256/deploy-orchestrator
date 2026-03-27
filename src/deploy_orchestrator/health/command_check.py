"""Command-based health check."""

from __future__ import annotations

import asyncio
import time

from deploy_orchestrator.health.http_check import HealthResult


class CommandHealthCheck:
    """Health check that runs a shell command and checks the exit code.

    Uses a shell so that builtins, pipes, and redirects work as expected.
    Commands come from operator-controlled manifests, not user input.
    """

    def __init__(
        self,
        command: str,
        timeout: float = 30.0,
        expected_exit_code: int = 0,
    ) -> None:
        self.command = command
        self.timeout = timeout
        self.expected_exit_code = expected_exit_code
        self.name = f"cmd:{command[:40]}"

    async def check(self) -> HealthResult:
        """Run the command via asyncio subprocess and check exit code."""
        start = time.monotonic()
        proc: asyncio.subprocess.Process | None = None
        try:
            proc = await asyncio.create_subprocess_shell(
                self.command,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout_bytes, stderr_bytes = await asyncio.wait_for(
                proc.communicate(),
                timeout=self.timeout,
            )
            elapsed = time.monotonic() - start

            stdout = stdout_bytes.decode("utf-8", errors="replace")
            stderr = stderr_bytes.decode("utf-8", errors="replace")
            exit_code = proc.returncode

            details = {
                "command": self.command,
                "exit_code": exit_code,
                "stdout": stdout,
                "stderr": stderr,
            }

            if exit_code == self.expected_exit_code:
                return HealthResult(
                    healthy=True,
                    message=f"Command exited with code {exit_code}",
                    response_time=elapsed,
                    details=details,
                )
            return HealthResult(
                healthy=False,
                message=f"Expected exit code {self.expected_exit_code}, got {exit_code}",
                response_time=elapsed,
                details=details,
            )

        except TimeoutError:
            elapsed = time.monotonic() - start
            if proc is not None:
                try:
                    proc.kill()
                except ProcessLookupError:
                    pass
            return HealthResult(
                healthy=False,
                message=f"Command timed out after {self.timeout}s",
                response_time=elapsed,
                details={"command": self.command, "error": "timeout"},
            )
        except Exception as exc:
            elapsed = time.monotonic() - start
            return HealthResult(
                healthy=False,
                message=f"Failed to run command: {exc}",
                response_time=elapsed,
                details={"command": self.command, "error": str(exc)},
            )
