"""Agent abstract base class and shared types.

All domain-specific agents must inherit from BaseAgent.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentContext:
    """Shared context passed between agents in the orchestration pipeline.

    This is the "state" of the LangGraph workflow.
    """

    alert_id: str = ""
    instance_id: str = ""
    project_space: str = ""
    source: str = ""

    # Inputs collected by various agents
    instance_info: dict[str, Any] = field(default_factory=dict)
    logs: list[dict[str, Any]] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    upstream_status: list[dict[str, Any]] = field(default_factory=list)
    code_changes: list[dict[str, Any]] = field(default_factory=list)
    operations: list[dict[str, Any]] = field(default_factory=list)

    # Diagnosis outputs
    error_pattern: str | None = None
    error_category: str | None = None
    root_cause: str | None = None
    confidence: float = 0.0
    evidence: list[dict[str, Any]] = field(default_factory=list)

    # Decision outputs
    recommended_action: str = "escalate"
    action_params: dict[str, Any] = field(default_factory=dict)
    justification: str = ""

    # Audit
    audit_trail: list[dict[str, Any]] = field(default_factory=list)

    # Control flow
    should_stop: bool = False
    stop_reason: str = ""

    def add_evidence(self, source: str, content: str, confidence: float = 1.0) -> None:
        """Add a piece of evidence to the context."""
        self.evidence.append(
            {
                "source": source,
                "content": content,
                "confidence": confidence,
            }
        )

    def add_audit(self, agent: str, action: str, details: dict[str, Any]) -> None:
        """Add an audit trail entry."""
        from datetime import datetime

        self.audit_trail.append(
            {
                "agent": agent,
                "action": action,
                "details": details,
                "timestamp": datetime.utcnow().isoformat(),
            }
        )


@dataclass
class AgentResult:
    """Result returned by an agent after processing."""

    success: bool = True
    output: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    context_updates: dict[str, Any] = field(default_factory=dict)


class BaseAgent(ABC):
    """Abstract base class for all AegisOps agents.

    Each agent is responsible for a specific domain of the diagnosis
    and decision pipeline.
    """

    def __init__(self, name: str, config: dict[str, Any] | None = None) -> None:
        self.name = name
        self.config = config or {}

    @abstractmethod
    async def run(self, context: AgentContext) -> AgentResult:
        """Execute the agent's primary logic.

        Args:
            context: Shared pipeline context containing all collected data

        Returns:
            AgentResult with output and optional context updates
        """
        ...

    async def health_check(self) -> dict[str, Any]:
        """Check if the agent is healthy and ready to process."""
        return {"status": "healthy", "agent": self.name}

    def _should_execute(self, context: AgentContext) -> bool:
        """Determine if this agent should run given the current context.

        Override in subclasses for conditional execution.
        """
        return not context.should_stop
