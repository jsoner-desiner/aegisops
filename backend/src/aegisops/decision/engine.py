"""Decision engine - the brain of the action selection pipeline.

Integrates rule matching, case statistics, confidence adjustment,
and decision tree evaluation to produce the final action recommendation.
"""

from dataclasses import dataclass, field
from typing import Any

from aegisops.decision.rules import RuleEngine, RuleMatch
from aegisops.decision.case_stats import CaseStatsService
from aegisops.decision.confidence import ConfidenceAdjuster
from aegisops.db.session import db_session
from aegisops.models import Decision, Diagnosis, Rule
from aegisops.messaging.kafka import get_kafka_client, TOPICS
from aegisops import logger


@dataclass
class DecisionOutput:
    """Final decision output."""

    decision_id: int = 0
    action: str = "escalate"
    parameters: dict[str, Any] = field(default_factory=dict)
    confidence: float = 0.0
    adjusted_confidence: float = 0.0
    matched_rule: str = ""
    rule_level: int = 0
    justification: str = ""
    case_stats: dict[str, Any] = field(default_factory=dict)
    is_auto_safe: bool = False
    requires_approval: bool = True


class DecisionEngine:
    """Main decision engine coordinating all sub-components.

    Pipeline:
        1. Load rules from database
        2. Match diagnosis against rules (3 levels)
        3. Query case statistics
        4. Adjust confidence
        5. Evaluate decision tree
        6. Output final action
    """

    def __init__(self) -> None:
        self._rule_engine = RuleEngine()
        self._case_service = CaseStatsService()
        self._confidence_adjuster = ConfidenceAdjuster()
        self._rules_loaded = False

    async def _ensure_rules_loaded(self) -> None:
        """Lazy load rules from database."""
        if self._rules_loaded:
            return

        try:
            async with db_session() as session:
                from sqlalchemy import select
                stmt = select(Rule).where(Rule.status == "active")
                result = await session.execute(stmt)
                db_rules = result.scalars().all()

                rules = []
                for r in db_rules:
                    from aegisops.decision.rules import Rule as DecisionRule
                    rules.append(
                        DecisionRule(
                            rule_id=r.rule_id,
                            name=r.name,
                            error_pattern=r.error_pattern,
                            error_category=r.error_category,
                            action=self._parse_action_from_yaml(r.rule_yaml),
                            parameters={},
                            min_confidence=float(r.min_confidence),
                            is_safe_to_rerun=r.is_safe_to_rerun,
                            conditions={},
                            status=r.status,
                        )
                    )

                self._rule_engine.load_rules(rules)
                self._rules_loaded = True

        except Exception as e:
            logger.error("rule_load_failed", error=str(e))
            # Use default rules as fallback
            self._rule_engine.load_rules([])
            self._rules_loaded = True

    def _parse_action_from_yaml(self, yaml_content: str) -> str:
        """Extract action from YAML rule content."""
        try:
            import yaml
            data = yaml.safe_load(yaml_content)
            return data.get("action", "escalate")
        except Exception:
            return "escalate"

    async def decide(self, diagnosis_context: dict[str, Any]) -> DecisionOutput:
        """Make a decision based on diagnosis context.

        Args:
            diagnosis_context: Output from the diagnosis engine containing:
                - diagnosis_id
                - error_pattern
                - error_category
                - confidence
                - evidence
                - context (code_changes, metrics, etc.)

        Returns:
            DecisionOutput with the recommended action
        """
        diagnosis_id = diagnosis_context.get("diagnosis_id", 0)
        error_pattern = diagnosis_context.get("error_pattern")
        error_category = diagnosis_context.get("error_category")
        base_confidence = diagnosis_context.get("confidence", 0.0)
        evidence = diagnosis_context.get("evidence", [])
        context = diagnosis_context.get("context", {})

        logger.info("decision_engine_start", diagnosis_id=diagnosis_id)

        # 1. Ensure rules are loaded
        await self._ensure_rules_loaded()

        # 2. Rule matching (3 levels)
        rule_match = await self._rule_engine.match(
            error_pattern=error_pattern,
            error_category=error_category,
            context={
                "confidence": base_confidence,
                "severity": diagnosis_context.get("severity", "P2"),
                "code_changes": bool(context.get("code_changes")),
            },
        )

        # 3. Get case statistics
        case_stats = {}
        if error_pattern:
            stats = await self._case_service.get_stats(error_pattern)
            case_stats = {
                "total_cases": stats.total_cases,
                "success_rate": stats.success_rate,
                "auto_rerun_success_rate": stats.auto_rerun_success_rate,
                "is_safe_for_auto": stats.is_safe_for_auto,
            }

        # 4. Adjust confidence
        confidence_result = await self._confidence_adjuster.adjust(
            base_confidence=base_confidence,
            error_pattern=error_pattern,
            rule_match_level=rule_match.level,
            evidence=evidence,
            context=context,
        )

        # 5. Evaluate decision tree
        output = self._evaluate_decision_tree(
            rule_match=rule_match,
            confidence_result=confidence_result,
            case_stats=case_stats,
            context=context,
        )

        # 6. Persist decision
        await self._persist_decision(diagnosis_id, output)

        # 7. Emit decision event
        await self._emit_decision_event(diagnosis_id, output)

        logger.info(
            "decision_engine_complete",
            diagnosis_id=diagnosis_id,
            action=output.action,
            confidence=output.adjusted_confidence,
        )

        return output

    def _evaluate_decision_tree(
        self,
        rule_match: RuleMatch,
        confidence_result: "ConfidenceAdjustment",
        case_stats: dict[str, Any],
        context: dict[str, Any],
    ) -> DecisionOutput:
        """Evaluate the decision tree to determine final action.

        Decision hierarchy:
        1. If auto-safe and rule allows auto → rerun
        2. If confidence >= 0.7 and known pattern → rerun_with_approval
        3. If confidence >= 0.4 → investigate
        4. Otherwise → escalate
        """
        adjusted_confidence = confidence_result.adjusted_confidence
        is_auto_safe = confidence_result.is_auto_safe

        # Determine action
        if is_auto_safe and rule_match.is_safe_to_rerun:
            action = "rerun"
            requires_approval = False
        elif adjusted_confidence >= 0.7 and rule_match.level <= 2:
            action = "rerun_with_approval"
            requires_approval = True
        elif adjusted_confidence >= 0.4:
            action = "investigate"
            requires_approval = True
        else:
            action = "escalate"
            requires_approval = True

        # Override for code fix scenarios
        if context.get("requires_code_fix") and adjusted_confidence >= 0.6:
            action = "fix_code"
            requires_approval = True

        # Build justification
        justification_parts = [
            f"Rule match: {rule_match.rule_name} (level {rule_match.level})",
            f"Base confidence: {confidence_result.original_confidence:.0%}",
            f"Adjusted confidence: {adjusted_confidence:.0%}",
        ]

        if case_stats.get("total_cases", 0) > 0:
            justification_parts.append(
                f"Historical success rate: {case_stats['success_rate']:.0%} "
                f"({case_stats['total_cases']} cases)"
            )

        justification_parts.append(f"Selected action: {action}")

        return DecisionOutput(
            action=action,
            parameters=rule_match.parameters,
            confidence=confidence_result.original_confidence,
            adjusted_confidence=adjusted_confidence,
            matched_rule=rule_match.rule_id,
            rule_level=rule_match.level,
            justification="\n".join(justification_parts),
            case_stats=case_stats,
            is_auto_safe=is_auto_safe,
            requires_approval=requires_approval,
        )

    async def _persist_decision(self, diagnosis_id: int, output: DecisionOutput) -> None:
        """Persist decision to database."""
        try:
            async with db_session() as session:
                decision = Decision(
                    diagnosis_id=diagnosis_id,
                    action=output.action,
                    parameters=output.parameters,
                    adjusted_confidence=output.adjusted_confidence,
                    matched_rule=output.matched_rule,
                    rule_level=output.rule_level,
                    result="pending",
                )
                session.add(decision)
                await session.flush()
                # 回填 decision_id 到输出对象，供下游 dispatcher 使用
                output.decision_id = decision.id
                await session.commit()
        except Exception as e:
            logger.error("persist_decision_failed", diagnosis_id=diagnosis_id, error=str(e))

    async def _emit_decision_event(
        self,
        diagnosis_id: int,
        output: DecisionOutput,
    ) -> None:
        """Emit decision made event to Kafka."""
        try:
            kafka = await get_kafka_client()
            await kafka.send(
                TOPICS["DECISION_MADE"],
                value={
                    "diagnosis_id": diagnosis_id,
                    "action": output.action,
                    "confidence": output.adjusted_confidence,
                    "matched_rule": output.matched_rule,
                    "requires_approval": output.requires_approval,
                },
            )
        except Exception as e:
            logger.error("emit_decision_event_failed", diagnosis_id=diagnosis_id, error=str(e))

    async def reload_rules(self) -> None:
        """Force reload rules from database."""
        self._rules_loaded = False
        await self._ensure_rules_loaded()
