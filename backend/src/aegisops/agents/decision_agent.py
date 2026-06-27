"""Decision Agent - Root cause analysis and action recommendation.

Responsibilities:
- Synthesize evidence from all previous agents
- Perform root cause analysis using LLM reasoning
- Recommend action based on confidence and context
- Generate justification for the decision
"""

import json
from typing import Any

from aegisops.agents.base import BaseAgent, AgentContext, AgentResult
from aegisops.agents.hermes_client import HermesSkillClient
from aegisops.cache.redis import cache_get
from aegisops import logger


class DecisionAgent(BaseAgent):
    """Decision Agent for root cause analysis and action recommendation."""

    def __init__(self, name: str, config: dict[str, Any] | None = None) -> None:
        super().__init__(name, config)
        self.min_confidence_for_auto = config.get("min_confidence_for_auto", 0.9)
        self.min_confidence_for_approval = config.get("min_confidence_for_approval", 0.7)
        self._hermes = HermesSkillClient()

    async def run(self, context: AgentContext) -> AgentResult:
        """Perform root cause analysis and recommend action."""
        logger.info("decision_agent_start", alert_id=context.alert_id)

        # 1. Gather all evidence
        evidence_summary = self._summarize_evidence(context)

        # 2. Root cause analysis via LLM
        root_cause = await self._analyze_root_cause(context, evidence_summary)

        # 3. Check case library for historical success rate
        case_stats = await self._check_case_history(context)

        # 4. Determine confidence
        confidence = self._calculate_confidence(context, root_cause, case_stats)

        # 5. Recommend action
        action = self._recommend_action(context, confidence, case_stats)

        # 6. Generate justification
        justification = self._generate_justification(
            context, root_cause, action, confidence, case_stats
        )

        return AgentResult(
            success=True,
            output={
                "root_cause": root_cause,
                "confidence": confidence,
                "recommended_action": action,
                "justification": justification,
                "case_stats": case_stats,
            },
            context_updates={
                "root_cause": root_cause,
                "confidence": confidence,
                "recommended_action": action,
                "justification": justification,
            },
        )

    def _summarize_evidence(self, context: AgentContext) -> str:
        """Summarize all collected evidence for LLM input."""
        parts = []
        for ev in context.evidence:
            parts.append(f"[{ev['source']}] {ev['content']} (confidence: {ev['confidence']})")
        return "\n".join(parts)

    async def _analyze_root_cause(
        self,
        context: AgentContext,
        evidence_summary: str,
    ) -> str:
        """Use LLM to perform root cause analysis."""
        prompt = f"""Analyze the following evidence and determine the root cause.

Alert: {context.alert_id}
Instance: {context.instance_id}
Error Pattern: {context.error_pattern or "unknown"}
Error Category: {context.error_category or "unknown"}

Evidence:
{evidence_summary}

Provide a concise root cause statement (1-2 sentences).
"""
        try:
            result = await self._hermes._fallback_to_llm(
                "root_cause_analysis",
                {
                    "alert_id": context.alert_id,
                    "evidence": evidence_summary,
                },
            )
            return result["output"].strip()
        except Exception as e:
            logger.error("decision_agent_rca_failed", alert_id=context.alert_id, error=str(e))
            return "Unable to determine root cause due to insufficient data"

    async def _check_case_history(self, context: AgentContext) -> dict[str, Any]:
        """Check historical case statistics for this error pattern."""
        if not context.error_pattern:
            return {"known": False, "success_rate": 0.0, "total_cases": 0}

        # Try cache first
        cache_key = f"case_stats:{context.error_pattern}"
        cached = await cache_get(cache_key)
        if cached:
            return cached

        # Placeholder: in production, query case_library table
        # For now, simulate based on pattern name
        simulated_rate = 0.85 if "cupid" in (context.error_pattern or "") else 0.5
        stats = {
            "known": True,
            "success_rate": simulated_rate,
            "total_cases": 42,
            "auto_rerun_success": simulated_rate > 0.8,
        }

        return stats

    def _calculate_confidence(
        self,
        context: AgentContext,
        root_cause: str,
        case_stats: dict[str, Any],
    ) -> float:
        """Calculate overall confidence score."""
        # Base confidence from error pattern match
        base_confidence = 0.5

        if context.error_pattern:
            base_confidence += 0.2

        if context.error_category:
            base_confidence += 0.1

        # Evidence quality
        high_confidence_evidence = sum(
            1 for ev in context.evidence if ev.get("confidence", 0) > 0.8
        )
        base_confidence += min(high_confidence_evidence * 0.05, 0.15)

        # Historical success rate
        if case_stats["known"]:
            base_confidence += case_stats["success_rate"] * 0.1

        return min(base_confidence, 1.0)

    def _recommend_action(
        self,
        context: AgentContext,
        confidence: float,
        case_stats: dict[str, Any],
    ) -> str:
        """Recommend action based on confidence and historical data."""
        # If no error pattern identified, always escalate
        if not context.error_pattern:
            return "escalate"

        # Check if safe to auto-rerun
        if (
            confidence >= self.min_confidence_for_auto
            and case_stats.get("auto_rerun_success", False)
            and context.error_category in ("infrastructure", "sql")
        ):
            return "rerun"

        # Medium confidence: button approval
        if confidence >= self.min_confidence_for_approval:
            return "rerun_with_approval"

        # Low confidence: investigate or escalate
        if confidence >= 0.4:
            return "investigate"

        return "escalate"

    def _generate_justification(
        self,
        context: AgentContext,
        root_cause: str,
        action: str,
        confidence: float,
        case_stats: dict[str, Any],
    ) -> str:
        """Generate human-readable justification for the decision."""
        parts = [f"Root Cause: {root_cause}"]
        parts.append(f"Confidence: {confidence:.0%}")

        if case_stats["known"]:
            parts.append(
                f"Historical Success Rate: {case_stats['success_rate']:.0%} "
                f"({case_stats['total_cases']} cases)"
            )

        action_desc = {
            "rerun": "自动重跑（历史成功率验证通过，置信度达标）",
            "rerun_with_approval": "按钮确认后重跑（需要人工确认）",
            "investigate": "提供排查建议（置信度不足，需进一步分析）",
            "escalate": "升级人工处理（未知故障或置信度过低）",
        }
        parts.append(f"Recommended Action: {action_desc.get(action, action)}")

        return "\n".join(parts)
