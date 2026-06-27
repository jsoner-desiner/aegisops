"""Multi-Agent orchestrator using a state-machine workflow.

The orchestrator coordinates multiple specialized agents in a pipeline,
feeding the output of each agent as context to the next.
"""

from typing import Any

from aegisops.agents.base import AgentContext, AgentResult
from aegisops.agents.monitor_agent import MonitorAgent
from aegisops.agents.log_agent import LogAgent
from aegisops.agents.metric_agent import MetricAgent
from aegisops.agents.decision_agent import DecisionAgent
from aegisops.agents.audit_agent import AuditAgent
from aegisops import logger


class Orchestrator:
    """Coordinates the Multi-Agent diagnosis and decision pipeline.

    Pipeline flow:
        1. MonitorAgent  - Alert triage and routing
        2. LogAgent      - Log parsing and error classification
        3. MetricAgent   - Time-series analysis
        4. DecisionAgent - Root cause analysis and action recommendation
        5. AuditAgent    - Compliance check and audit trail

    Each agent can:
        - Update the shared context
        - Signal to stop the pipeline (e.g., escalate immediately)
        - Request human intervention
    """

    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = config or {}
        self._agents: list = [
            MonitorAgent("monitor", self.config.get("monitor", {})),
            LogAgent("log", self.config.get("log", {})),
            MetricAgent("metric", self.config.get("metric", {})),
            DecisionAgent("decision", self.config.get("decision", {})),
            AuditAgent("audit", self.config.get("audit", {})),
        ]

    async def run(self, alert_data: dict[str, Any]) -> AgentContext:
        """Run the full agent pipeline for an alert.

        Args:
            alert_data: Raw alert data from monitoring system

        Returns:
            Final AgentContext with all diagnosis and decision outputs
        """
        # Initialize context from alert
        context = AgentContext(
            alert_id=alert_data["alert_id"],
            instance_id=alert_data["instance_id"],
            project_space=alert_data.get("project_space", ""),
            source=alert_data["source"],
        )

        logger.info(
            "orchestrator_pipeline_start",
            alert_id=context.alert_id,
            instance_id=context.instance_id,
        )

        for agent in self._agents:
            if context.should_stop:
                logger.info(
                    "orchestrator_pipeline_stopped",
                    alert_id=context.alert_id,
                    reason=context.stop_reason,
                    at_agent=agent.name,
                )
                break

            try:
                result = await agent.run(context)

                if not result.success:
                    logger.warning(
                        "agent_execution_failed",
                        agent=agent.name,
                        alert_id=context.alert_id,
                        error=result.error,
                    )
                    context.should_stop = True
                    context.stop_reason = f"{agent.name} failed: {result.error}"
                    continue

                # Apply context updates
                for key, value in result.context_updates.items():
                    if hasattr(context, key):
                        setattr(context, key, value)

                context.add_audit(
                    agent=agent.name,
                    action="executed",
                    details=result.output,
                )

                logger.info(
                    "agent_execution_complete",
                    agent=agent.name,
                    alert_id=context.alert_id,
                )

            except Exception as e:
                logger.error(
                    "agent_execution_exception",
                    agent=agent.name,
                    alert_id=context.alert_id,
                    error=str(e),
                )
                context.should_stop = True
                context.stop_reason = f"{agent.name} exception: {str(e)}"

        logger.info(
            "orchestrator_pipeline_complete",
            alert_id=context.alert_id,
            action=context.recommended_action,
            confidence=context.confidence,
        )

        return context

    async def run_single_agent(
        self,
        agent_name: str,
        context: AgentContext,
    ) -> AgentResult:
        """Run a single agent by name (for testing or manual invocation).

        Args:
            agent_name: Name of the agent to run
            context: Current pipeline context

        Returns:
            AgentResult from the specified agent
        """
        for agent in self._agents:
            if agent.name == agent_name:
                return await agent.run(context)
        raise ValueError(f"Unknown agent: {agent_name}")

    def get_agent_list(self) -> list[str]:
        """Return list of registered agent names."""
        return [agent.name for agent in self._agents]
