"""Log Agent - Log analysis and error classification.

Responsibilities:
- Fetch logs from multiple sources (SQL, Cupid, Mixed)
- Classify log type (SQL error, Cupid error, resource error, etc.)
- Extract error patterns and error categories
- Identify relevant log snippets for diagnosis
"""

import json
import re
from typing import Any

from aegisops.adapter import get_adapter
from aegisops.agents.base import BaseAgent, AgentContext, AgentResult
from aegisops.agents.hermes_client import HermesSkillClient
from aegisops import logger


# Error pattern registry (simplified - full version loads from DB)
ERROR_PATTERNS = {
    "cupid_master_stop": {
        "pattern": r"ODPS-0730012.*kube master stop",
        "category": "infrastructure",
        "description": "Cupid container master process stopped unexpectedly",
    },
    "cupid_resource_insufficient": {
        "pattern": r"ODPS-0730012.*(?:resource|memory|cpu).*(?:insufficient|exceeded|not enough)",
        "category": "infrastructure",
        "description": "Cupid container resource insufficient",
    },
    "sql_syntax_error": {
        "pattern": r"ODPS-0130071.*Invalid",
        "category": "sql",
        "description": "SQL syntax error",
    },
    "sql_permission_denied": {
        "pattern": r"ODPS-0420095.*Access Denied",
        "category": "sql",
        "description": "SQL permission denied",
    },
    "data_not_found": {
        "pattern": r"ODPS-0130131.*Table not found",
        "category": "data",
        "description": "Table or partition not found",
    },
    "udf_error": {
        "pattern": r"ODPS-0123055.*UDF",
        "category": "udf",
        "description": "UDF execution error",
    },
}


class LogAgent(BaseAgent):
    """Log Agent for parsing and classifying error logs."""

    def __init__(self, name: str, config: dict[str, Any] | None = None) -> None:
        super().__init__(name, config)
        self.max_log_lines = config.get("max_log_lines", 500)
        self._hermes = HermesSkillClient()

    async def run(self, context: AgentContext) -> AgentResult:
        """Fetch and analyze logs for the failed instance."""
        logger.info("log_agent_start", alert_id=context.alert_id)

        # 1. Fetch logs from platform adapter
        logs = await self._fetch_logs(context)
        if not logs:
            logger.warning("log_agent_no_logs", alert_id=context.alert_id)
            return AgentResult(
                success=True,
                output={"logs_found": False},
            )

        # 2. Classify log type
        log_types = self._classify_log_types(logs)

        # 3. Extract error patterns
        patterns_found = self._extract_error_patterns(logs)

        # 4. Build evidence
        for pattern in patterns_found:
            context.add_evidence(
                source="log_analysis",
                content=f"Pattern '{pattern['name']}': {pattern['description']}",
                confidence=0.9,
            )

        # 5. Use LLM for deeper analysis if pattern unclear
        if not patterns_found or patterns_found[0].get("confidence", 0) < 0.7:
            llm_analysis = await self._llm_log_analysis(logs, context)
            if llm_analysis:
                patterns_found.append(llm_analysis)

        # Determine primary error pattern
        primary_pattern = patterns_found[0] if patterns_found else None

        return AgentResult(
            success=True,
            output={
                "logs_found": True,
                "log_types": log_types,
                "patterns_found": [p["name"] for p in patterns_found],
                "primary_pattern": primary_pattern["name"] if primary_pattern else None,
            },
            context_updates={
                "logs": logs,
                "error_pattern": primary_pattern["name"] if primary_pattern else None,
                "error_category": primary_pattern.get("category") if primary_pattern else None,
            },
        )

    async def _fetch_logs(self, context: AgentContext) -> list[dict[str, Any]]:
        """Fetch logs from the platform adapter."""
        try:
            adapter = get_adapter(context.source, {})
            log_entries = await adapter.get_instance_logs(context.instance_id)
            return [
                {
                    "type": entry.log_type,
                    "content": entry.content,
                    "timestamp": entry.timestamp,
                    "level": entry.level,
                }
                for entry in log_entries
            ]
        except Exception as e:
            logger.error("log_agent_fetch_failed", alert_id=context.alert_id, error=str(e))
            return []

    def _classify_log_types(self, logs: list[dict[str, Any]]) -> list[str]:
        """Classify the types of logs present."""
        types = set()
        for log in logs:
            types.add(log.get("type", "unknown"))
        return list(types)

    def _extract_error_patterns(
        self, logs: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Extract known error patterns from logs."""
        found = []
        all_text = "\n".join(log.get("content", "") for log in logs)

        for name, pattern_info in ERROR_PATTERNS.items():
            if re.search(pattern_info["pattern"], all_text, re.IGNORECASE):
                found.append(
                    {
                        "name": name,
                        "category": pattern_info["category"],
                        "description": pattern_info["description"],
                        "confidence": 0.95,  # Regex match = high confidence
                    }
                )

        return found

    async def _llm_log_analysis(
        self,
        logs: list[dict[str, Any]],
        context: AgentContext,
    ) -> dict[str, Any] | None:
        """Use LLM for deeper log analysis when regex patterns don't match."""
        # Truncate logs to avoid token overflow
        log_text = "\n".join(log.get("content", "") for log in logs[:50])

        prompt = f"""Analyze these logs and identify the error pattern.

Instance: {context.instance_id}
Project: {context.project_space}

Logs:
```
{log_text[:4000]}
```

Respond with JSON:
{{
    "name": "pattern_identifier",
    "category": "infrastructure|sql|data|udf|other",
    "description": "Brief description of the error",
    "confidence": 0.0-1.0
}}
"""

        try:
            result = await self._hermes._fallback_to_llm(
                "log_analysis",
                {"logs": log_text[:4000], "instance_id": context.instance_id},
            )
            # Parse the LLM output
            parsed = json.loads(result["output"])
            return {
                "name": parsed.get("name", "unknown"),
                "category": parsed.get("category", "other"),
                "description": parsed.get("description", ""),
                "confidence": parsed.get("confidence", 0.5),
                "source": "llm",
            }
        except Exception as e:
            logger.error("log_agent_llm_failed", alert_id=context.alert_id, error=str(e))
            return None
