"""Pre/post deployment hook execution."""

from __future__ import annotations

import enum
import shlex
import subprocess
import time
from dataclasses import dataclass


class HookType(enum.Enum):
    PRE_DEPLOY = "pre_deploy"
    POST_DEPLOY = "post_deploy"


@dataclass(frozen=True)
class HookResult:
    success: bool
    output: str
    duration: float


class Hook:
    """A single lifecycle hook backed by a shell command."""

    def __init__(self, command: str, service: str | None, hook_type: HookType) -> None:
        self.command = command
        self.service = service
        self.hook_type = hook_type

    def run(self, timeout: float = 300.0) -> HookResult:
        """Execute the hook command in a subprocess.

        The command is split via :func:`shlex.split` and executed without a
        shell to avoid command-injection vulnerabilities.
        """
        start = time.monotonic()
        try:
            argv = shlex.split(self.command)
        except ValueError as exc:
            return HookResult(
                success=False,
                output=f"Invalid command syntax: {exc}",
                duration=0.0,
            )

        try:
            proc = subprocess.run(
                argv,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            duration = time.monotonic() - start
            output = (proc.stdout + proc.stderr).strip()
            return HookResult(success=proc.returncode == 0, output=output, duration=duration)
        except subprocess.TimeoutExpired:
            duration = time.monotonic() - start
            return HookResult(
                success=False, output=f"Hook timed out after {timeout}s", duration=duration
            )
        except OSError as exc:
            duration = time.monotonic() - start
            return HookResult(
                success=False, output=f"Failed to execute hook: {exc}", duration=duration
            )

    def __repr__(self) -> str:
        svc = f" (service={self.service})" if self.service else ""
        return f"<Hook {self.hook_type.value}: {self.command!r}{svc}>"


class HookRunner:
    """Executes a sequence of hooks, stopping on first failure."""

    def __init__(self, hooks: list[Hook]) -> None:
        self.hooks = hooks

    def run_all(self, timeout: float = 300.0) -> list[HookResult]:
        """Run hooks sequentially, aborting after the first failure.

        Args:
            timeout: Per-hook timeout in seconds.

        Returns:
            List of HookResult objects for each hook that was executed.
            If a hook fails, the list ends with that failure.
        """
        results: list[HookResult] = []
        for hook in self.hooks:
            result = hook.run(timeout=timeout)
            results.append(result)
            if not result.success:
                break
        return results
