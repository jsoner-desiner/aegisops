"""Execution module for AegisOps.

Provides the executor framework and dispatcher for translating
decision engine output into concrete platform actions.
"""

from aegisops.execution.base import BaseExecutor, ExecutionResult
from aegisops.execution.rerun_executor import RerunExecutor
from aegisops.execution.code_fix_executor import CodeFixExecutor
from aegisops.execution.dispatcher import ExecutionDispatcher

__all__ = [
    "BaseExecutor",
    "ExecutionResult",
    "RerunExecutor",
    "CodeFixExecutor",
    "ExecutionDispatcher",
]
