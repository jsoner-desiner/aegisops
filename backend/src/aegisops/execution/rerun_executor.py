"""Instance rerun executor.

Triggers a rerun on the scheduling platform and polls until the
instance reaches a terminal state.  Supports automatic retries
with exponential back-off.
"""

import asyncio
import time
from typing import Any

from tenacity import retry, stop_after_attempt, wait_exponential

from aegisops.adapter.base import PlatformAdapter
from aegisops.execution.base import BaseExecutor, ExecutionResult
from aegisops import logger


# 平台实例的终端状态集合
_TERMINAL_STATES = {"SUCCESS", "FAILED", "CANCELLED"}
# 超时状态
_TIMEOUT_STATUS = "TIMEOUT"


class RerunExecutor(BaseExecutor):
    """Executor for rerunning a failed scheduling instance.

    Flow:
        1. Trigger rerun via platform adapter
        2. Poll for completion
        3. On FAILED / CANCELLED → retry up to *max_retries* times
        4. On TIMEOUT → return failure immediately

    Args:
        adapter: A PlatformAdapter instance for the target platform.
        max_retries: Maximum number of automatic retries (default 3).
        max_delay_seconds: Upper bound for retry delay (default 600).
    """

    def __init__(
        self,
        adapter: PlatformAdapter,
        max_retries: int = 3,
        max_delay_seconds: int = 600,
    ) -> None:
        super().__init__(name="rerun")
        self.adapter = adapter
        self.max_retries = max_retries
        self.max_delay_seconds = max_delay_seconds
        # 自动重跑不需要人工审批
        self.requires_approval = False

    # ------------------------------------------------------------------
    # Preconditions
    # ------------------------------------------------------------------

    async def validate_preconditions(self, instance_id: str, params: dict[str, Any]) -> bool:
        """Check adapter health and instance status before rerunning.

        The instance must NOT be in RUNNING or SUCCESS state.
        """
        # 检查平台适配器健康状态
        try:
            health = await self.adapter.health_check()
            if not health.get("healthy", False):
                logger.error(
                    "rerun_precondition_adapter_unhealthy",
                    instance_id=instance_id,
                    health=health,
                )
                return False
        except Exception as exc:
            logger.error(
                "rerun_precondition_health_check_failed",
                instance_id=instance_id,
                error=str(exc),
            )
            return False

        # 检查实例当前状态，RUNNING / SUCCESS 不允许重跑
        try:
            status = await self.adapter.get_instance_status(instance_id)
            if status in ("RUNNING", "SUCCESS"):
                logger.warning(
                    "rerun_precondition_invalid_status",
                    instance_id=instance_id,
                    status=status,
                )
                return False
        except Exception as exc:
            logger.error(
                "rerun_precondition_status_check_failed",
                instance_id=instance_id,
                error=str(exc),
            )
            return False

        return True

    # ------------------------------------------------------------------
    # Execute
    # ------------------------------------------------------------------

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=30))
    async def execute(self, instance_id: str, params: dict[str, Any]) -> ExecutionResult:
        """Execute rerun with automatic retry on transient failures.

        Uses tenacity to protect the adapter call itself.  Internal
        logic handles *max_retries* re-reruns when the instance
        finishes with FAILED or CANCELLED.
        """
        start = time.monotonic()
        logger.info("rerun_start", instance_id=instance_id, params=params)

        result = await self._execute_with_retries(
            instance_id=instance_id,
            params=params,
            attempt=0,
            start=start,
        )

        result.execution_time_ms = (time.monotonic() - start) * 1000
        logger.info(
            "rerun_finished",
            instance_id=instance_id,
            success=result.success,
            execution_time_ms=result.execution_time_ms,
        )
        return result

    async def _execute_with_retries(
        self,
        instance_id: str,
        params: dict[str, Any],
        attempt: int,
        start: float,
    ) -> ExecutionResult:
        """Core rerun logic with recursive retry support."""
        try:
            # 1. 触发平台重跑
            rerun_resp = await self.adapter.rerun_instance(instance_id, params)

            # 2. 轮询等待完成
            poll_result = await self.adapter.poll_instance_completion(
                instance_id,
                timeout_seconds=params.get("timeout_seconds", 300),
                interval_seconds=params.get("interval_seconds", 10),
            )

            final_status = poll_result.get("status", "UNKNOWN")

            # 3. 根据最终状态处理
            if final_status == "SUCCESS":
                return ExecutionResult(
                    success=True,
                    action="rerun",
                    instance_id=instance_id,
                    output={
                        "final_status": final_status,
                        "rerun_response": rerun_resp,
                        "poll_result": poll_result,
                        "attempt": attempt + 1,
                    },
                )

            if final_status in ("FAILED", "CANCELLED"):
                # 还有重试次数则递归重试
                if attempt < self.max_retries - 1:
                    delay = min(60 * (attempt + 1), self.max_delay_seconds)
                    logger.warning(
                        "rerun_instance_failed_retrying",
                        instance_id=instance_id,
                        status=final_status,
                        attempt=attempt + 1,
                        max_retries=self.max_retries,
                        delay=delay,
                    )
                    await asyncio.sleep(delay)
                    return await self._execute_with_retries(
                        instance_id, params, attempt + 1, start
                    )

                # 重试次数耗尽
                return ExecutionResult(
                    success=False,
                    action="rerun",
                    instance_id=instance_id,
                    output={
                        "final_status": final_status,
                        "rerun_response": rerun_resp,
                        "poll_result": poll_result,
                        "attempt": attempt + 1,
                    },
                    error=(
                        f"Instance {instance_id} rerun resulted in {final_status} "
                        f"after {attempt + 1} attempt(s)"
                    ),
                )

            if final_status == _TIMEOUT_STATUS:
                return ExecutionResult(
                    success=False,
                    action="rerun",
                    instance_id=instance_id,
                    error="Execution timed out",
                    output={"final_status": final_status, "attempt": attempt + 1},
                )

            # 未知状态
            return ExecutionResult(
                success=False,
                action="rerun",
                instance_id=instance_id,
                error=f"Unknown terminal status: {final_status}",
                output={"final_status": final_status, "attempt": attempt + 1},
            )

        except Exception as exc:
            logger.error(
                "rerun_execute_exception",
                instance_id=instance_id,
                attempt=attempt + 1,
                error=str(exc),
            )
            return ExecutionResult(
                success=False,
                action="rerun",
                instance_id=instance_id,
                error=str(exc),
                output={"attempt": attempt + 1},
            )

    # ------------------------------------------------------------------
    # Rollback (audit-only for reruns)
    # ------------------------------------------------------------------

    async def rollback(self, instance_id: str, params: dict[str, Any]) -> None:
        """Log rollback for audit purposes.

        Actual rerun operations cannot be reversed; this method only
        records the intent for compliance and auditing.
        """
        logger.warning(
            "rerun_rollback_audit_only",
            executor=self.name,
            instance_id=instance_id,
            params=params,
            message="Rerun operations cannot be rolled back. Audit record created.",
        )

    # ------------------------------------------------------------------
    # Dry-run
    # ------------------------------------------------------------------

    async def dry_run(self, instance_id: str, params: dict[str, Any]) -> dict[str, Any]:
        """Describe what the rerun would do without executing it."""
        # 尝试获取当前状态以提供更详细的 dry-run 信息
        try:
            current_status = await self.adapter.get_instance_status(instance_id)
        except Exception:
            current_status = "UNKNOWN"

        return {
            "executor": self.name,
            "instance_id": instance_id,
            "params": params,
            "requires_approval": self.requires_approval,
            "current_status": current_status,
            "max_retries": self.max_retries,
            "max_delay_seconds": self.max_delay_seconds,
            "description": (
                f"Would trigger a rerun on instance {instance_id} "
                f"(current status: {current_status}). "
                f"Up to {self.max_retries} retries with max delay "
                f"{self.max_delay_seconds}s."
            ),
        }
