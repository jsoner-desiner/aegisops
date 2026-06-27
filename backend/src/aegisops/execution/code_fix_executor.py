"""Code fix executor.

Handles automated code fix proposals by leveraging the Hermes Agent
to review and apply patches.  Because code modifications are high-risk,
this executor **always** requires manual approval before execution.
"""

import os
import time
from typing import Any

from aegisops.agents.hermes_client import HermesSkillClient
from aegisops.execution.base import BaseExecutor, ExecutionResult
from aegisops import logger


# 代码修复安全等级：critical
_SAFETY_LEVEL = "critical"


class CodeFixExecutor(BaseExecutor):
    """Executor for applying code fixes to resolve operational failures.

    Safety:
        safety_level = "critical"
        requires_approval = True  (always)

    Flow:
        1. Extract fix_suggestion, file_path, branch from params
        2. Ask Hermes Agent to review the fix (code_review skill)
        3. If review passes, apply the fix (code_apply skill)
        4. Return ExecutionResult with patch / diff details

    Args:
        hermes_client: HermesSkillClient for Agent interaction.
        git_repo_url: Optional repository URL for context.
    """

    # 安全等级标识
    safety_level: str = _SAFETY_LEVEL

    def __init__(
        self,
        hermes_client: HermesSkillClient,
        git_repo_url: str | None = None,
    ) -> None:
        super().__init__(name="code_fix")
        self.hermes_client = hermes_client
        self.git_repo_url = git_repo_url
        # 代码修复必须经过人工审批
        self.requires_approval = True

    # ------------------------------------------------------------------
    # Preconditions
    # ------------------------------------------------------------------

    async def validate_preconditions(self, instance_id: str, params: dict[str, Any]) -> bool:
        """Validate that fix suggestion and file path are present and valid.

        Checks:
            - fix_suggestion is non-empty
            - file_path is a well-formed path (not absolute path to system dirs)
        """
        fix_suggestion = params.get("fix_suggestion", "")
        if not fix_suggestion or not fix_suggestion.strip():
            logger.error(
                "code_fix_precondition_empty_suggestion",
                instance_id=instance_id,
            )
            return False

        file_path = params.get("file_path", "")
        if not file_path:
            logger.error(
                "code_fix_precondition_no_file_path",
                instance_id=instance_id,
            )
            return False

        # 基本路径合法性检查：不允许系统目录、不允许 ..
        normalized = os.path.normpath(file_path)
        if normalized.startswith("..") or normalized.startswith("/etc") or normalized.startswith("/root"):
            logger.error(
                "code_fix_precondition_invalid_path",
                instance_id=instance_id,
                file_path=file_path,
            )
            return False

        return True

    # ------------------------------------------------------------------
    # Execute
    # ------------------------------------------------------------------

    async def execute(self, instance_id: str, params: dict[str, Any]) -> ExecutionResult:
        """Execute the code fix pipeline.

        Steps:
            1. Send fix suggestion to Hermes code_review skill for review
            2. If approved by review → send to code_apply skill
            3. Return result with patch / diff info
        """
        start = time.monotonic()
        logger.info("code_fix_start", instance_id=instance_id, safety_level=self.safety_level)

        fix_suggestion = params.get("fix_suggestion", "")
        file_path = params.get("file_path", "")
        branch = params.get("branch", "main")

        try:
            # --- 第 1 步：Agent 审查修复建议 ---
            review_result = await self.hermes_client.invoke_skill(
                skill_name="code_review",
                inputs={
                    "fix_suggestion": fix_suggestion,
                    "file_path": file_path,
                    "branch": branch,
                    "git_repo_url": self.git_repo_url,
                },
                context={"instance_id": instance_id},
            )

            review_output = review_result.get("output", "")
            # 简单检查 review 结果是否通过（包含 APPROVE / LGTM 等关键字）
            review_passed = self._check_review_approval(review_output)

            if not review_passed:
                elapsed_ms = (time.monotonic() - start) * 1000
                logger.warning(
                    "code_fix_review_rejected",
                    instance_id=instance_id,
                    review_output=review_output,
                )
                return ExecutionResult(
                    success=False,
                    action="code_fix",
                    instance_id=instance_id,
                    output={
                        "review_result": review_result,
                        "review_passed": False,
                    },
                    error="Code review rejected by Agent. Fix not applied.",
                    execution_time_ms=elapsed_ms,
                )

            # --- 第 2 步：应用修复 ---
            apply_result = await self.hermes_client.invoke_skill(
                skill_name="code_apply",
                inputs={
                    "fix_suggestion": fix_suggestion,
                    "file_path": file_path,
                    "branch": branch,
                    "git_repo_url": self.git_repo_url,
                },
                context={"instance_id": instance_id},
            )

            elapsed_ms = (time.monotonic() - start) * 1000
            logger.info(
                "code_fix_applied",
                instance_id=instance_id,
                file_path=file_path,
                branch=branch,
                execution_time_ms=elapsed_ms,
            )

            return ExecutionResult(
                success=True,
                action="code_fix",
                instance_id=instance_id,
                output={
                    "review_result": review_result,
                    "apply_result": apply_result,
                    "file_path": file_path,
                    "branch": branch,
                    "patch": apply_result.get("patch", ""),
                    "diff": apply_result.get("diff", ""),
                },
                execution_time_ms=elapsed_ms,
            )

        except Exception as exc:
            elapsed_ms = (time.monotonic() - start) * 1000
            logger.error(
                "code_fix_execute_exception",
                instance_id=instance_id,
                error=str(exc),
            )
            return ExecutionResult(
                success=False,
                action="code_fix",
                instance_id=instance_id,
                error=str(exc),
                execution_time_ms=elapsed_ms,
            )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _check_review_approval(review_output: str) -> bool:
        """Check if the Agent's review output indicates approval.

        Looks for common approval keywords in the review text.
        """
        approved_keywords = ("APPROVE", "LGTM", "APPROVED", "PASS", "OK")
        upper_output = review_output.upper()
        return any(kw in upper_output for kw in approved_keywords)

    # ------------------------------------------------------------------
    # Dry-run
    # ------------------------------------------------------------------

    async def dry_run(self, instance_id: str, params: dict[str, Any]) -> dict[str, Any]:
        """Describe the code fix that would be applied."""
        fix_suggestion = params.get("fix_suggestion", "")[:200]  # 截断过长内容
        return {
            "executor": self.name,
            "instance_id": instance_id,
            "params": {
                "file_path": params.get("file_path", ""),
                "branch": params.get("branch", "main"),
                "fix_suggestion_preview": fix_suggestion,
            },
            "requires_approval": self.requires_approval,
            "safety_level": self.safety_level,
            "git_repo_url": self.git_repo_url,
            "description": (
                f"Would apply code fix to {params.get('file_path', 'N/A')} "
                f"on branch '{params.get('branch', 'main')}'. "
                f"Safety level: {self.safety_level}. "
                f"Requires manual approval."
            ),
        }
