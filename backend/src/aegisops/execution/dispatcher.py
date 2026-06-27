"""Execution dispatcher.

Receives decision output from the decision engine and routes it to
the appropriate executor.  Handles approval workflows: actions that
require manual approval are parked in ``pending_approval`` state until
a human operator confirms or rejects them.
"""

from datetime import datetime, timezone
from typing import Any

from aegisops.db.session import db_session
from aegisops.decision.engine import DecisionOutput
from aegisops.execution.base import BaseExecutor, ExecutionResult
from aegisops.messaging.kafka import get_kafka_client, TOPICS
from aegisops.models import Decision
from aegisops import logger

# 默认执行者名称（自动执行时使用）
_EXECUTOR_USER = "agent:execution_dispatcher"

# 待审批状态
_PENDING_APPROVAL = "pending_approval"
_CANCELLED = "cancelled"


class ExecutionDispatcher:
    """Routes decision output to the correct executor.

    Registered actions:
        - rerun       → RerunExecutor
        - code_fix    → CodeFixExecutor
        - investigate → placeholder (requires_approval)
        - escalate    → placeholder (requires_approval)

    The dispatcher also persists execution results to the Decision
    table and emits Kafka events for downstream consumers.
    """

    def __init__(self) -> None:
        # 执行器注册表：action_name → executor instance
        self._executors: dict[str, BaseExecutor] = {}
        # 待审批决策缓存：decision_id → (executor, instance_id, params)
        self._pending_approvals: dict[int, tuple[BaseExecutor, str, dict[str, Any]]] = {}

    # ------------------------------------------------------------------
    # Registry
    # ------------------------------------------------------------------

    def register_executor(self, action: str, executor: BaseExecutor) -> None:
        """Register an executor for a given action type.

        Args:
            action: Action name (e.g., 'rerun', 'code_fix').
            executor: A BaseExecutor instance.
        """
        self._executors[action] = executor
        logger.info("executor_registered", action=action, executor=executor.name)

    def get_executor(self, action: str) -> BaseExecutor | None:
        """Look up the executor registered for *action*.

        Args:
            action: Action name.

        Returns:
            The registered BaseExecutor, or None if not found.
        """
        return self._executors.get(action)

    # ------------------------------------------------------------------
    # Dispatch
    # ------------------------------------------------------------------

    async def dispatch(
        self,
        decision_output: DecisionOutput,
        instance_id: str,
    ) -> ExecutionResult:
        """Dispatch a decision to the appropriate executor.

        If the executor requires approval the decision is parked in
        *pending_approval* state and an approval request is sent.
        Otherwise the action is executed immediately.

        Args:
            decision_output: Output from DecisionEngine.
            instance_id: Target instance identifier.

        Returns:
            ExecutionResult.  For pending-approval actions the result
            will have ``success=False`` and ``error`` set to indicate
            pending status.
        """
        action = decision_output.action
        params = decision_output.parameters
        executor = self.get_executor(action)

        if executor is None:
            logger.error("dispatch_no_executor", action=action, instance_id=instance_id)
            result = ExecutionResult(
                success=False,
                action=action,
                instance_id=instance_id,
                error=f"No executor registered for action: {action}",
            )
            await self._update_decision(decision_output, result)
            return result

        logger.info(
            "dispatch_start",
            action=action,
            instance_id=instance_id,
            executor=executor.name,
            requires_approval=executor.requires_approval,
        )

        # 前置条件检查
        pre_ok = await executor.validate_preconditions(instance_id, params)
        if not pre_ok:
            logger.warning("dispatch_preconditions_failed", action=action, instance_id=instance_id)
            result = ExecutionResult(
                success=False,
                action=action,
                instance_id=instance_id,
                error="Pre-condition validation failed",
            )
            await self._update_decision(decision_output, result)
            return result

        # 需要人工审批的分支
        if executor.requires_approval:
            result = ExecutionResult(
                success=False,
                action=action,
                instance_id=instance_id,
                error=_PENDING_APPROVAL,
                output={"status": _PENDING_APPROVAL},
            )
            # 缓存待审批的决策信息
            self._pending_approvals[decision_output.decision_id] = (
                executor,
                instance_id,
                params,
            )
            # 发送审批请求
            await self._send_approval_request(decision_output, instance_id, executor)
            await self._update_decision(decision_output, result)
            return result

        # 全自动执行
        result = await executor.execute(instance_id, params)

        # 后置验证
        post_ok = await executor.post_validate(instance_id, result)
        if not post_ok:
            logger.warning("dispatch_post_validate_failed", action=action, instance_id=instance_id)
            await executor.rollback(instance_id, params)
            result = ExecutionResult(
                success=False,
                action=action,
                instance_id=instance_id,
                error="Post-validation failed; rollback triggered",
                output=result.output,
            )

        await self._update_decision(decision_output, result)
        await self._emit_execution_event(decision_output, result, instance_id)
        return result

    # ------------------------------------------------------------------
    # Approval callback
    # ------------------------------------------------------------------

    async def handle_approval(
        self,
        decision_id: int,
        approved: bool,
        approver: str,
    ) -> ExecutionResult:
        """Handle a human approval / rejection callback.

        Args:
            decision_id: The Decision record id.
            approved: True to execute, False to cancel.
            approver: Identifier of the approving user.

        Returns:
            ExecutionResult from the actual execution (if approved)
            or a cancellation result (if rejected).
        """
        pending = self._pending_approvals.pop(decision_id, None)

        if pending is None:
            logger.error("approval_no_pending_decision", decision_id=decision_id)
            return ExecutionResult(
                success=False,
                action="unknown",
                instance_id="",
                error=f"No pending approval found for decision_id={decision_id}",
            )

        executor, instance_id, params = pending

        if not approved:
            logger.info(
                "approval_rejected",
                decision_id=decision_id,
                approver=approver,
                instance_id=instance_id,
            )
            result = ExecutionResult(
                success=False,
                action=executor.name,
                instance_id=instance_id,
                error=_CANCELLED,
                output={"status": _CANCELLED, "approver": approver},
            )
            # 更新数据库
            await self._update_decision_by_id(decision_id, result, executed_by=f"user:{approver}")
            await self._emit_execution_event_by_id(decision_id, executor.name, result, instance_id)
            return result

        # 审批通过 → 执行动作
        logger.info(
            "approval_granted_executing",
            decision_id=decision_id,
            approver=approver,
            instance_id=instance_id,
        )
        result = await executor.execute(instance_id, params)

        # 后置验证
        post_ok = await executor.post_validate(instance_id, result)
        if not post_ok:
            logger.warning("approval_execute_post_validate_failed", instance_id=instance_id)
            await executor.rollback(instance_id, params)
            result = ExecutionResult(
                success=False,
                action=executor.name,
                instance_id=instance_id,
                error="Post-validation failed after approval; rollback triggered",
                output=result.output,
            )

        await self._update_decision_by_id(decision_id, result, executed_by=f"user:{approver}")
        await self._emit_execution_event_by_id(decision_id, executor.name, result, instance_id)
        return result

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    async def _send_approval_request(
        self,
        decision_output: DecisionOutput,
        instance_id: str,
        executor: BaseExecutor,
    ) -> None:
        """Send an approval request to the notification system.

        通过 NotificationGateway 将审批请求发送到钉钉/邮件等渠道，
        包含三按钮交互卡片供审批人确认或拒绝。
        """
        logger.info(
            "approval_request_sending",
            decision_id=decision_output.decision_id,
            action=decision_output.action,
            instance_id=instance_id,
            executor=executor.name,
            confidence=decision_output.adjusted_confidence,
        )

        try:
            from aegisops.notification.gateway import NotificationGateway

            # 获取审批人（从决策上下文的 instance owner 或默认值班人员）
            approver = decision_output.parameters.get("approver", "oncall_duty")

            gateway = NotificationGateway()
            await gateway.notify_approval_request(
                decision_id=decision_output.decision_id,
                instance_id=instance_id,
                action=decision_output.action,
                confidence=decision_output.adjusted_confidence,
                justification=decision_output.justification,
                approver=approver,
            )

            logger.info(
                "approval_request_sent",
                decision_id=decision_output.decision_id,
                approver=approver,
            )
        except Exception as exc:
            logger.error(
                "approval_request_notification_failed",
                decision_id=decision_output.decision_id,
                error=str(exc),
            )

    async def _update_decision(
        self,
        decision_output: DecisionOutput,
        result: ExecutionResult,
    ) -> None:
        """Persist execution result to the Decision record."""
        try:
            async with db_session() as session:
                from sqlalchemy import select
                stmt = select(Decision).where(Decision.id == decision_output.decision_id)
                db_decision = (await session.execute(stmt)).scalar_one_or_none()

                if db_decision is not None:
                    db_decision.executed_at = datetime.now(timezone.utc)
                    db_decision.executed_by = _EXECUTOR_USER
                    db_decision.result = "success" if result.success else "failed"
                    db_decision.result_detail = {
                        "output": result.output,
                        "error": result.error,
                        "execution_time_ms": result.execution_time_ms,
                    }
                    await session.commit()

        except Exception as exc:
            logger.error(
                "update_decision_failed",
                decision_id=decision_output.decision_id,
                error=str(exc),
            )

    async def _update_decision_by_id(
        self,
        decision_id: int,
        result: ExecutionResult,
        executed_by: str = _EXECUTOR_USER,
    ) -> None:
        """Persist execution result to the Decision record by id."""
        try:
            async with db_session() as session:
                from sqlalchemy import select
                stmt = select(Decision).where(Decision.id == decision_id)
                db_decision = (await session.execute(stmt)).scalar_one_or_none()

                if db_decision is not None:
                    db_decision.executed_at = datetime.now(timezone.utc)
                    db_decision.executed_by = executed_by
                    db_decision.result = "success" if result.success else "failed"
                    db_decision.result_detail = {
                        "output": result.output,
                        "error": result.error,
                        "execution_time_ms": result.execution_time_ms,
                    }
                    await session.commit()

        except Exception as exc:
            logger.error(
                "update_decision_by_id_failed",
                decision_id=decision_id,
                error=str(exc),
            )

    async def _emit_execution_event(
        self,
        decision_output: DecisionOutput,
        result: ExecutionResult,
        instance_id: str,
    ) -> None:
        """Emit ACTION_EXECUTED event to Kafka."""
        try:
            kafka = await get_kafka_client()
            await kafka.send(
                TOPICS["ACTION_EXECUTED"],
                value={
                    "decision_id": decision_output.decision_id,
                    "action": decision_output.action,
                    "instance_id": instance_id,
                    "success": result.success,
                    "error": result.error,
                    "execution_time_ms": result.execution_time_ms,
                },
            )
        except Exception as exc:
            logger.error(
                "emit_action_executed_failed",
                decision_id=decision_output.decision_id,
                error=str(exc),
            )

    async def _emit_execution_event_by_id(
        self,
        decision_id: int,
        action: str,
        result: ExecutionResult,
        instance_id: str,
    ) -> None:
        """Emit ACTION_EXECUTED event to Kafka by decision id."""
        try:
            kafka = await get_kafka_client()
            await kafka.send(
                TOPICS["ACTION_EXECUTED"],
                value={
                    "decision_id": decision_id,
                    "action": action,
                    "instance_id": instance_id,
                    "success": result.success,
                    "error": result.error,
                    "execution_time_ms": result.execution_time_ms,
                },
            )
        except Exception as exc:
            logger.error(
                "emit_action_executed_by_id_failed",
                decision_id=decision_id,
                error=str(exc),
            )
