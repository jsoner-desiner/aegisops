"""Metric Agent - Time-series analysis and capacity insights.

Responsibilities:
- Query time-series metrics for the failed instance
- Detect anomalies in CPU, memory, disk, network
- Identify capacity trends and resource bottlenecks
- Correlate metric anomalies with failure time
"""

from datetime import datetime, timedelta
from typing import Any

from aegisops.agents.base import BaseAgent, AgentContext, AgentResult
from aegisops.agents.hermes_client import HermesSkillClient
from aegisops import logger


class MetricAgent(BaseAgent):
    """Metric Agent for time-series analysis."""

    def __init__(self, name: str, config: dict[str, Any] | None = None) -> None:
        super().__init__(name, config)
        self.lookback_hours = config.get("lookback_hours", 4)
        self._hermes = HermesSkillClient()

    async def run(self, context: AgentContext) -> AgentResult:
        """Analyze metrics for the failed instance."""
        logger.info("metric_agent_start", alert_id=context.alert_id)

        # 1. Fetch metrics (placeholder - integrate with Prometheus/GreptimeDB)
        metrics = await self._fetch_metrics(context)

        # 2. Detect anomalies
        anomalies = self._detect_anomalies(metrics)

        # 3. Capacity analysis
        capacity = self._analyze_capacity(metrics)

        # 4. Build evidence
        for anomaly in anomalies:
            context.add_evidence(
                source="metric_analysis",
                content=f"Metric anomaly: {anomaly['metric']} = {anomaly['value']} ({anomaly['severity']})",
                confidence=anomaly.get("confidence", 0.8),
            )

        # 5. LLM summary for complex cases
        summary = ""
        if len(anomalies) > 2 or capacity.get("trend") == "degrading":
            summary = await self._llm_metric_summary(metrics, anomalies, context)

        return AgentResult(
            success=True,
            output={
                "metrics_found": bool(metrics),
                "anomalies_detected": len(anomalies),
                "anomalies": anomalies,
                "capacity_status": capacity,
                "summary": summary,
            },
            context_updates={
                "metrics": {
                    "anomalies": anomalies,
                    "capacity": capacity,
                    "raw": metrics,
                },
            },
        )

    async def _fetch_metrics(self, context: AgentContext) -> dict[str, Any]:
        """Fetch time-series metrics for the instance.

        In production, query Prometheus/GreptimeDB/CloudWatch.
        """
        # Placeholder: return simulated metrics
        return {
            "cpu_percent": {
                "current": 85.5,
                "avg_1h": 72.3,
                "max_1h": 98.1,
                "trend": "increasing",
            },
            "memory_percent": {
                "current": 92.1,
                "avg_1h": 88.5,
                "max_1h": 95.2,
                "trend": "stable_high",
            },
            "disk_io_mbps": {
                "current": 120.5,
                "avg_1h": 45.2,
                "max_1h": 150.3,
                "trend": "spike",
            },
        }

    def _detect_anomalies(self, metrics: dict[str, Any]) -> list[dict[str, Any]]:
        """Detect metric anomalies based on thresholds."""
        anomalies = []
        thresholds = {
            "cpu_percent": {"warn": 80, "critical": 95},
            "memory_percent": {"warn": 85, "critical": 95},
            "disk_io_mbps": {"warn": 100, "critical": 200},
        }

        for metric_name, values in metrics.items():
            current = values.get("current", 0)
            threshold = thresholds.get(metric_name, {})

            if current >= threshold.get("critical", 999):
                anomalies.append(
                    {
                        "metric": metric_name,
                        "value": current,
                        "severity": "critical",
                        "confidence": 0.95,
                    }
                )
            elif current >= threshold.get("warn", 999):
                anomalies.append(
                    {
                        "metric": metric_name,
                        "value": current,
                        "severity": "warning",
                        "confidence": 0.8,
                    }
                )

        return anomalies

    def _analyze_capacity(self, metrics: dict[str, Any]) -> dict[str, Any]:
        """Analyze capacity trends."""
        trends = []
        for metric_name, values in metrics.items():
            trend = values.get("trend", "stable")
            if trend in ("increasing", "spike", "degrading"):
                trends.append({"metric": metric_name, "trend": trend})

        return {
            "trend": "degrading" if len(trends) > 1 else "stable",
            "degrading_metrics": trends,
            "recommendation": "consider_scaling" if len(trends) > 1 else "monitor",
        }

    async def _llm_metric_summary(
        self,
        metrics: dict[str, Any],
        anomalies: list[dict[str, Any]],
        context: AgentContext,
    ) -> str:
        """Use LLM to generate a summary of metric findings."""
        prompt = f"""Summarize these metric findings for instance {context.instance_id}.

Anomalies detected ({len(anomalies)}):
"""
        for a in anomalies:
            prompt += f"- {a['metric']}: {a['value']} ({a['severity']})\n"

        prompt += f"""
Metrics:
{metrics}

Provide a 1-2 sentence summary focusing on the root cause implication.
"""
        try:
            result = await self._hermes._fallback_to_llm(
                "metric_summary",
                {"metrics": metrics, "anomalies": anomalies},
            )
            return result["output"]
        except Exception:
            return ""
