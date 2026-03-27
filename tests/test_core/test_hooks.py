"""Tests for deploy_orchestrator.core.hooks."""

from __future__ import annotations

from deploy_orchestrator.core.hooks import Hook, HookRunner, HookType


class TestHook:
    def test_hook_success(self):
        """A hook running 'echo hello' succeeds and captures output."""
        hook = Hook(command="echo hello", service=None, hook_type=HookType.PRE_DEPLOY)
        result = hook.run()

        assert result.success is True
        assert "hello" in result.output
        assert result.duration >= 0

    def test_hook_failure(self):
        """A hook running 'exit 1' fails with success=False."""
        hook = Hook(command="exit 1", service=None, hook_type=HookType.PRE_DEPLOY)
        result = hook.run()

        assert result.success is False

    def test_hook_timeout(self):
        """A hook that exceeds its timeout is killed and reports failure."""
        hook = Hook(command="sleep 10", service=None, hook_type=HookType.POST_DEPLOY)
        result = hook.run(timeout=0.1)

        assert result.success is False
        assert "timed out" in result.output.lower()


class TestHookRunner:
    def test_hook_runner_all_succeed(self):
        """HookRunner with two successful hooks returns two success results."""
        hooks = [
            Hook(command="echo first", service=None, hook_type=HookType.PRE_DEPLOY),
            Hook(command="echo second", service=None, hook_type=HookType.PRE_DEPLOY),
        ]
        runner = HookRunner(hooks)
        results = runner.run_all()

        assert len(results) == 2
        assert all(r.success for r in results)
        assert "first" in results[0].output
        assert "second" in results[1].output

    def test_hook_runner_stops_on_failure(self):
        """HookRunner stops after the first failure -- third hook never runs."""
        hooks = [
            Hook(command="echo ok", service=None, hook_type=HookType.PRE_DEPLOY),
            Hook(command="exit 1", service=None, hook_type=HookType.PRE_DEPLOY),
            Hook(command="echo should-not-run", service=None, hook_type=HookType.PRE_DEPLOY),
        ]
        runner = HookRunner(hooks)
        results = runner.run_all()

        assert len(results) == 2
        assert results[0].success is True
        assert results[1].success is False
