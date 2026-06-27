"""Audit Agent - Compliance check and audit trail.

Responsibilities:
- Verify all operations comply with security policies
- Check for sensitive data exposure in logs/diagnoses
- Ensure proper authorization for automated actions
- Generate complete audit trail
"""

from typing import Any

from aegisops.agents.base import BaseAgent, AgentContext, AgentResult
from aegisops import logger


class AuditAgent(BaseAgent):
    """Audit Agent for compliance and security checks."""

    def __init__(self, name: str, config: dict[str, Any] | None = None) -> None:
        super().__init__(name, config)
        self.sensitive_patterns = config.get(
            "sensitive_patterns",
            [r"password\s*=\s*[^\s]+", r"token\s*=\s*[^\s]+", r"sk-[a-zA-Z0-9]{20,}"],
        )
        self.max_auto_confidence = config.get("max_auto_confidence", 0.9)
        self.min_historical_success = config.get("min_historical_success", 0.8)

    async def run(self, context: AgentContext) -> AgentResult:
        """Perform compliance audit on the pipeline results."""
        logger.info("audit_agent_start", alert_id=context.alert_id)

        violations = []

        # 1. Check for sensitive data in logs
        sensitive_findings = self._check_sensitive_data(context)
        if sensitive_findings:
            violations.append(
                {
                    "type": "sensitive_data_exposure",
                    "details": sensitive_findings,
                    "severity": "high",
                }
            )

        # 2. Verify auto-action safety
        safety_check = self._check_auto_action_safety(context)
        if not safety_check["safe"]:
            violations.append(
                {
                    "type": "unsafe_auto_action",
                    "details": safety_check["reason"],
                    "severity": "critical",
                }
            )
            # Override action to require approval
            context.recommended_action = "rerun_with_approval"

        # 3. Check authorization
        auth_check = self._check_authorization(context)
        if not auth_check["authorized"]:
            violations.append(
                {
                    "type": "unauthorized_action",
                    "details": auth_check["reason"],
                    "severity": "critical",
                }
            )
            context.recommended_action = "escalate"

        # 4. Generate audit record
        audit_record = self._generate_audit_record(context, violations)

        return AgentResult(
            success=True,
            output={
                "audit_passed": len(violations) == 0,
                "violations": violations,
                "final_action": context.recommended_action,
                "audit_record": audit_record,
            },
        )

    def _check_sensitive_data(self, context: AgentContext) -> list[dict[str, Any]]:
        """Check logs and diagnoses for sensitive data exposure."""
        import re

        findings = []
        for log in context.logs:
            content = log.get("content", "")
            for pattern in self.sensitive_patterns:
                matches = re.findall(pattern, content, re.IGNORECASE)
                if matches:
                    findings.append(
                        {
                            "log_type": log.get("type", "unknown"),
                            "pattern_matched": pattern,
                            "count": len(matches),
                        }
                    )
        return findings

    def _check_auto_action_safety(self, context: AgentContext) -> dict[str, Any]:
        """Check if automatic action is safe to execute."""
        if context.recommended_action != "rerun":
            return {"safe": True}

        # Must meet all safety criteria for auto-rerun
        reasons = []

        if context.confidence < self.max_auto_confidence:
            reasons.append(f"Confidence {context.confidence:.2f} < threshold {self.max_auto_confidence}")

        # Check if there were recent code changes
        if context.code_changes:
            reasons.append("Recent code changes detected")

        if reasons:
            return {"safe": False, "reason": "; ".join(reasons)}

        return {"safe": True}

    def _check_authorization(self, context: AgentContext) -> dict[str, Any]:
        """Check if the recommended action is authorized."""
        # Placeholder: in production, check IAM policies
        # For now, code fixes always require extra authorization
        if context.recommended_action == "fix_code":
            return {
                "authorized": False,
                "reason": "Code fix requires explicit human authorization",
            }
        return {"authorized": True}

    def _generate_audit_record(
        self,
        context: AgentContext,
        violations: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Generate a complete audit record for this diagnosis."""
        from datetime import datetime

        return {
            "alert_id": context.alert_id,
            "instance_id": context.instance_id,
            "pipeline_agents": [entry["agent"] for entry in context.audit_trail],
            "final_action": context.recommended_action,
            "confidence": context.confidence,
            "violations": violations,
            "timestamp": datetime.utcnow().isoformat(),
        }
