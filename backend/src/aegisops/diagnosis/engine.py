"""Diagnosis Engine - High-level diagnosis orchestration.

The DiagnosisEngine bridges the Agent pipeline with the rest of the system:
- Receives alerts from the message bus
- Runs the Multi-Agent pipeline
- Stores results in the database
- Emits events for downstream processing
"""

import json
from typing import Any

from aegisops.agents import Orchestrator, AgentContext
from aegisops.agents.hermes_client import HermesSkillClient
from aegisops.db.session import db_session
from aegisops.models import Alert, Diagnosis
from aegisops.messaging.kafka import get_kafka_client, TOPICS
from aegisops import logger


class DiagnosisEngine:
    """High-level engine for running diagnoses and managing results.

    Usage:
        engine = DiagnosisEngine()
        await engine.run_diagnosis(alert_data)
    """

    def __init__(self) -> None:
        self._orchestrator = Orchestrator()
        self._hermes = HermesSkillClient()

    async def run_diagnosis(self, alert_data: dict[str, Any]) -> AgentContext:
        """Run a complete diagnosis for an alert.

        Args:
            alert_data: Alert event data from the message bus

        Returns:
            Final AgentContext with diagnosis results
        """
        alert_id = alert_data["alert_id"]
        logger.info("diagnosis_engine_start", alert_id=alert_id)

        # 1. Update alert status in DB
        await self._update_alert_status(alert_id, "diagnosing")

        # 2. Run the agent pipeline
        context = await self._orchestrator.run(alert_data)

        # 3. Persist diagnosis results
        diagnosis_id = await self._persist_diagnosis(context)

        # 4. Generate report
        report = await self._generate_report(context)

        # 5. Emit diagnosis completed event
        await self._emit_completion_event(alert_id, context, diagnosis_id)

        logger.info(
            "diagnosis_engine_complete",
            alert_id=alert_id,
            diagnosis_id=diagnosis_id,
            action=context.recommended_action,
        )

        return context

    async def _update_alert_status(self, alert_id: str, status: str) -> None:
        """Update alert status in database."""
        try:
            async with db_session() as session:
                from sqlalchemy import select
                stmt = select(Alert).where(Alert.alert_id == alert_id)
                result = await session.execute(stmt)
                alert = result.scalar_one_or_none()
                if alert:
                    alert.status = status
                    await session.commit()
        except Exception as e:
            logger.error("update_alert_status_failed", alert_id=alert_id, error=str(e))

    async def _persist_diagnosis(self, context: AgentContext) -> int:
        """Persist diagnosis results to database.

        Returns:
            Diagnosis ID
        """
        try:
            async with db_session() as session:
                from sqlalchemy import select
                stmt = select(Alert).where(Alert.alert_id == context.alert_id)
                result = await session.execute(stmt)
                alert = result.scalar_one_or_none()

                if not alert:
                    logger.error("alert_not_found_for_diagnosis", alert_id=context.alert_id)
                    return 0

                diagnosis = Diagnosis(
                    alert_id=alert.id,
                    error_pattern=context.error_pattern,
                    error_category=context.error_category,
                    confidence=context.confidence,
                    severity="P2",  # TODO: derive from context
                    root_cause_summary=context.root_cause or "",
                    evidence=context.evidence,
                    context={
                        "instance_info": context.instance_info,
                        "metrics": context.metrics,
                        "upstream_status": context.upstream_status,
                        "code_changes": context.code_changes,
                        "operations": context.operations,
                    },
                    conclusion_json={
                        "action": context.recommended_action,
                        "action_params": context.action_params,
                        "justification": context.justification,
                        "confidence": context.confidence,
                    },
                )
                session.add(diagnosis)
                await session.commit()
                await session.refresh(diagnosis)
                return diagnosis.id
        except Exception as e:
            logger.error("persist_diagnosis_failed", alert_id=context.alert_id, error=str(e))
            return 0

    async def _generate_report(self, context: AgentContext) -> str:
        """Generate human-readable diagnosis report."""
        # Simple report generation - can be enhanced with LLM
        lines = [
            f"# Diagnosis Report: {context.alert_id}",
            "",
            f"**Instance**: {context.instance_id}",
            f"**Error Pattern**: {context.error_pattern or 'Unknown'}",
            f"**Error Category**: {context.error_category or 'Unknown'}",
            f"**Confidence**: {context.confidence:.0%}",
            "",
            "## Root Cause",
            context.root_cause or "Unable to determine root cause",
            "",
            "## Evidence",
        ]

        for ev in context.evidence:
            lines.append(f"- [{ev['source']}] {ev['content']}")

        lines.extend([
            "",
            "## Recommended Action",
            f"**Action**: {context.recommended_action}",
            f"**Justification**: {context.justification}",
        ])

        return "\n".join(lines)

    async def _emit_completion_event(
        self,
        alert_id: str,
        context: AgentContext,
        diagnosis_id: int,
    ) -> None:
        """Emit diagnosis completion event to Kafka."""
        try:
            kafka = await get_kafka_client()
            await kafka.send(
                TOPICS["DIAGNOSIS_COMPLETED"],
                value={
                    "alert_id": alert_id,
                    "diagnosis_id": diagnosis_id,
                    "error_pattern": context.error_pattern,
                    "error_category": context.error_category,
                    "confidence": context.confidence,
                    "recommended_action": context.recommended_action,
                    "should_stop": context.should_stop,
                    "stop_reason": context.stop_reason,
                },
                key=alert_id,
            )
        except Exception as e:
            logger.error("emit_completion_event_failed", alert_id=alert_id, error=str(e))
