"""Executor abstract base class.

Defines the unified interface for executing actions. All concrete
executors (rerun, code_fix, investigate, escalate) must inherit
from BaseExecutor and implement the execute() method.
"""

import asyncio
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

from aegisops import logger


@dataclass
class ExecutionResult:
    """Standardized result returned by every executor.

    Attributes:
        success: Whether the execution succeeded.
        action: The action type that was executed.
        instance_id: Target instance identifier.
        output: Arbitrary output data produced by the executor.
        error: Error message if execution failed, None otherwise.
        execution_time_ms: Wall-clock execution time in milliseconds.
    """

    success: bool
    action: str
    instance_id: str
    output: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    execution_time_ms: float = 0.0


class BaseExecutor(ABC):
    """Abstract base class for action executors.

    Lifecycle:
        1. validate_preconditions()  -- optional pre-flight checks
        2. execute()                  -- perform the actual action
        3. post_validate()           -- optional post-flight validation
        4. rollback()                -- optional rollback on failure

    Subclasses may override any method but must implement execute().
    """

    def __init__(self, name: str) -> None:
        self.name = name
        # 子类可设置此属性标记是否需要人工审批，默认 False
        self.requires_approval: bool = False

    # ------------------------------------------------------------------
    # Core interface
    # ------------------------------------------------------------------

    @abstractmethod
    async def execute(self, instance_id: str, params: dict[str, Any]) -> ExecutionResult:
        """Execute the action on the given instance.

        Args:
            instance_id: Target instance identifier.
            params: Action-specific parameters.

        Returns:
            ExecutionResult with success/failure details.
        """
        ...

    # ------------------------------------------------------------------
    # Optional lifecycle hooks (default implementations provided)
    # ------------------------------------------------------------------

    async def validate_preconditions(self, instance_id: str, params: dict[str, Any]) -> bool:
        """Validate pre-conditions before execution.

        Default implementation always returns True.
        Override in subclass to add specific checks.

        Args:
            instance_id: Target instance identifier.
            params: Action-specific parameters.

        Returns:
            True if pre-conditions are satisfied.
        """
        return True

    async def post_validate(self, instance_id: str, result: ExecutionResult) -> bool:
        """Validate the result after execution.

        Default implementation checks result.success.
        Override in subclass to add additional assertions.

        Args:
            instance_id: Target instance identifier.
            result: The execution result to validate.

        Returns:
            True if the result is acceptable.
        """
        return result.success

    async def rollback(self, instance_id: str, params: dict[str, Any]) -> None:
        """Roll back a failed execution.

        Default implementation is a no-op. Subclasses that support
        rollback should override this method.

        Args:
            instance_id: Target instance identifier.
            params: Original action parameters.
        """
        logger.warning(
            "rollback_not_implemented",
            executor=self.name,
            instance_id=instance_id,
        )

    async def dry_run(self, instance_id: str, params: dict[str, Any]) -> dict[str, Any]:
        """Simulate execution without making any changes.

        Returns a description of what *would* happen so operators
        can review before approving.

        Args:
            instance_id: Target instance identifier.
            params: Action-specific parameters.

        Returns:
            Description dict with planned action details.
        """
        return {
            "executor": self.name,
            "instance_id": instance_id,
            "params": params,
            "requires_approval": self.requires_approval,
            "description": f"Dry-run of {self.name} on {instance_id}",
        }
