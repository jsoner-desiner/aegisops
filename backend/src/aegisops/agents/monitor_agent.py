"""Monitor Agent - First line of defense.

Responsibilities:
- Alert noise reduction (deduplication, suppression)
- Severity validation and adjustment
- Routing to appropriate on-call engineer
- Quick triage: is this a known pattern?
"""

from datetime import datetime, timedelta
from typing import Any

from aegisops.agents.base import BaseAgent, AgentContext, AgentResult
from aegisops.cache.redis import cache_get, cache_set
from aegisops import logger


class MonitorAgent(BaseAgent):
    """Monitor Agent for alert triage and initial filtering."""

    def __init__(self, name: str, config: dict[str, Any] | None = None) -> None:
        super().__init__(name, config)
        self.dedup_window_minutes = config.get("dedup_window_minutes", 30)
        self.suppression_patterns = config.get("suppression_patterns", [])

    async def run(self, context: AgentContext) -> AgentResult:
        """Triage the alert and determine if it should proceed."""
        logger.info("monitor_agent_start", alert_id=context.alert_id)

        # 1. Check for duplicates
        is_duplicate = await self._check_duplicate(context)
        if is_duplicate:
            logger.info("monitor_agent_duplicate_detected", alert_id=context.alert_id)
            return AgentResult(
                success=True,
                output={"action": "suppressed", "reason": "duplicate"},
                context_updates={"should_stop": True, "stop_reason": "Duplicate alert suppressed"},
            )

        # 2. Check suppression patterns
        should_suppress = self._check_suppression(context)
        if should_suppress:
            logger.info("monitor_agent_suppressed", alert_id=context.alert_id)
            return AgentResult(
                success=True,
                output={"action": "suppressed", "reason": "pattern_match"},
                context_updates={"should_stop": True, "stop_reason": "Suppressed by pattern"},
            )

        # 3. Severity validation
        severity = self._validate_severity(context)

        # 4. Check if known pattern (quick cache lookup)
        known_pattern = await self._check_known_pattern(context)

        return AgentResult(
            success=True,
            output={
                "severity_validated": severity,
                "known_pattern": known_pattern,
                "routing": self._determine_routing(context),
            },
            context_updates={
                "error_pattern": known_pattern.get("pattern") if known_pattern else None,
            },
        )

    async def _check_duplicate(self, context: AgentContext) -> bool:
        """Check if this alert is a duplicate within the dedup window."""
        cache_key = f"alert:dedup:{context.instance_id}"
        cached = await cache_get(cache_key)
        if cached:
            return True

        # Set dedup marker
        await cache_set(
            cache_key,
            {"alert_id": context.alert_id, "timestamp": datetime.utcnow().isoformat()},
            expire_seconds=self.dedup_window_minutes * 60,
        )
        return False

    def _check_suppression(self, context: AgentContext) -> bool:
        """Check if alert matches any suppression pattern."""
        # Simple pattern matching - can be enhanced with regex
        instance_info = context.instance_info or {}
        node_name = instance_info.get("node_name", "")

        for pattern in self.suppression_patterns:
            if pattern in node_name:
                return True
        return False

    def _validate_severity(self, context: AgentContext) -> str:
        """Validate and potentially adjust severity."""
        # P0 alerts during business hours might be downgraded if not critical
        # P3 alerts for core infrastructure might be upgraded
        # For now, pass through
        return "P2"  # Default

    async def _check_known_pattern(self, context: AgentContext) -> dict[str, Any] | None:
        """Quick cache lookup for known error patterns."""
        # This is a lightweight check before full diagnosis
        # Full pattern matching happens in LogAgent
        return None

    def _determine_routing(self, context: AgentContext) -> dict[str, Any]:
        """Determine which team/person should handle this alert."""
        return {
            "primary_owner": context.instance_info.get("owner", "ops_team"),
            "escalation_path": ["ops_team", "sre_team", "dev_team"],
        }
