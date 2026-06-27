"""Integration tests for execution layer."""

import pytest

from aegisops.execution.base import BaseExecutor, ExecutionResult
from aegisops.execution.dispatcher import ExecutionDispatcher
from aegisops.decision.engine import DecisionOutput


class MockExecutor(BaseExecutor):
    """Mock executor for testing."""

    def __init__(self, name="mock", requires_approval=False, should_fail=False):
        super().__init__(name)
        self.requires_approval = requires_approval
        self.should_fail = should_fail
        self.executed = False

    async def execute(self, instance_id: str, params: dict) -> ExecutionResult:
        self.executed = True
        if self.should_fail:
            return ExecutionResult(
                success=False, action=self.name, instance_id=instance_id, error="mock failure"
            )
        return ExecutionResult(
            success=True, action=self.name, instance_id=instance_id, output={"mock": True}
        )


class TestExecutionDispatcher:
    """Test execution dispatcher with mock executors."""

    @pytest.fixture
    def dispatcher(self):
        """Create dispatcher with mock executors."""
        d = ExecutionDispatcher()
        d.register_executor("rerun", MockExecutor("rerun", requires_approval=False))
        d.register_executor("fix_code", MockExecutor("fix_code", requires_approval=True))
        return d

    @pytest.mark.asyncio
    async def test_auto_execute(self, dispatcher):
        """Actions not requiring approval should execute immediately."""
        decision = DecisionOutput(
            decision_id=1,
            action="rerun",
            parameters={},
            confidence=0.9,
            adjusted_confidence=0.9,
        )
        result = await dispatcher.dispatch(decision, "instance-001")
        assert result.success is True
        assert result.action == "rerun"

    @pytest.mark.asyncio
    async def test_pending_approval(self, dispatcher):
        """Actions requiring approval should be parked in pending state."""
        decision = DecisionOutput(
            decision_id=2,
            action="fix_code",
            parameters={},
            confidence=0.8,
            adjusted_confidence=0.8,
        )
        result = await dispatcher.dispatch(decision, "instance-001")
        assert result.success is False
        assert "pending_approval" in result.error

    @pytest.mark.asyncio
    async def test_approve_execution(self, dispatcher):
        """Approved pending decision should be executed."""
        decision = DecisionOutput(
            decision_id=3,
            action="fix_code",
            parameters={},
            confidence=0.8,
            adjusted_confidence=0.8,
        )
        # First dispatch to park it
        await dispatcher.dispatch(decision, "instance-001")

        # Then approve
        result = await dispatcher.handle_approval(3, approved=True, approver="test_user")
        assert result.success is True
        assert result.action == "fix_code"

    @pytest.mark.asyncio
    async def test_reject_execution(self, dispatcher):
        """Rejected pending decision should be cancelled."""
        decision = DecisionOutput(
            decision_id=4,
            action="fix_code",
            parameters={},
            confidence=0.8,
            adjusted_confidence=0.8,
        )
        await dispatcher.dispatch(decision, "instance-001")

        result = await dispatcher.handle_approval(4, approved=False, approver="test_user")
        assert result.success is False
        assert "cancelled" in result.error

    @pytest.mark.asyncio
    async def test_no_executor(self, dispatcher):
        """Unknown action should return error."""
        decision = DecisionOutput(
            decision_id=5,
            action="unknown_action",
            parameters={},
            confidence=0.5,
        )
        result = await dispatcher.dispatch(decision, "instance-001")
        assert result.success is False
        assert "No executor registered" in result.error
