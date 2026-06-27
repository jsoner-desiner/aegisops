"""Rule engine with three-level matching and YAML-based rule definitions.

The rule engine implements the Harness Engineering principle:
- Agent does semantic understanding
- Rules do deterministic matching and action selection
"""

from dataclasses import dataclass, field
from typing import Any

import yaml

from aegisops import logger


@dataclass
class RuleMatch:
    """Result of a rule match."""

    matched: bool = False
    rule_id: str = ""
    rule_name: str = ""
    level: int = 0  # 1=exact, 2=category, 3=default
    action: str = "escalate"
    parameters: dict[str, Any] = field(default_factory=dict)
    confidence_adjustment: float = 0.0
    is_safe_to_rerun: bool = False
    conditions: dict[str, Any] = field(default_factory=dict)
    justification: str = ""


@dataclass
class Rule:
    """A single decision rule."""

    rule_id: str
    name: str
    error_pattern: str | None = None
    error_category: str | None = None
    action: str = "escalate"
    parameters: dict[str, Any] = field(default_factory=dict)
    min_confidence: float = 0.7
    is_safe_to_rerun: bool = False
    conditions: dict[str, Any] = field(default_factory=dict)
    status: str = "active"

    @classmethod
    def from_yaml(cls, rule_id: str, yaml_content: str) -> "Rule":
        """Parse a rule from YAML content."""
        data = yaml.safe_load(yaml_content)
        return cls(
            rule_id=rule_id,
            name=data.get("name", rule_id),
            error_pattern=data.get("error_pattern"),
            error_category=data.get("error_category"),
            action=data.get("action", "escalate"),
            parameters=data.get("parameters", {}),
            min_confidence=data.get("min_confidence", 0.7),
            is_safe_to_rerun=data.get("is_safe_to_rerun", False),
            conditions=data.get("conditions", {}),
            status=data.get("status", "active"),
        )

    def to_yaml(self) -> str:
        """Serialize rule to YAML."""
        data = {
            "name": self.name,
            "action": self.action,
            "min_confidence": self.min_confidence,
            "is_safe_to_rerun": self.is_safe_to_rerun,
        }
        if self.error_pattern:
            data["error_pattern"] = self.error_pattern
        if self.error_category:
            data["error_category"] = self.error_category
        if self.parameters:
            data["parameters"] = self.parameters
        if self.conditions:
            data["conditions"] = self.conditions
        return yaml.dump(data, allow_unicode=True, sort_keys=False)


class RuleEngine:
    """Decision rule engine with three-level matching.

    Matching order:
        1. Exact pattern match (error_pattern)
        2. Category match (error_category)
        3. Default fallback (_default.yaml)
    """

    def __init__(self) -> None:
        self._rules: dict[str, Rule] = {}
        self._default_rule: Rule | None = None
        self._pattern_index: dict[str, list[Rule]] = {}
        self._category_index: dict[str, list[Rule]] = {}

    def load_rules(self, rules: list[Rule]) -> None:
        """Load rules into the engine and build indexes."""
        self._rules = {}
        self._pattern_index = {}
        self._category_index = {}

        for rule in rules:
            if rule.status != "active":
                continue

            self._rules[rule.rule_id] = rule

            if rule.rule_id == "_default":
                self._default_rule = rule
                continue

            if rule.error_pattern:
                self._pattern_index.setdefault(rule.error_pattern, []).append(rule)

            if rule.error_category:
                self._category_index.setdefault(rule.error_category, []).append(rule)

        if self._default_rule is None:
            # Create a default fallback rule
            self._default_rule = Rule(
                rule_id="_default",
                name="Default Escalation",
                action="escalate",
            )

        logger.info(
            "rules_loaded",
            total_rules=len(self._rules),
            pattern_rules=len(self._pattern_index),
            category_rules=len(self._category_index),
        )

    async def match(
        self,
        error_pattern: str | None,
        error_category: str | None,
        context: dict[str, Any],
    ) -> RuleMatch:
        """Perform three-level rule matching.

        Args:
            error_pattern: Exact error pattern from diagnosis
            error_category: Error category from diagnosis
            context: Additional context (severity, confidence, etc.)

        Returns:
            RuleMatch with the best matching rule
        """
        # Level 1: Exact pattern match
        if error_pattern:
            match = self._match_level1(error_pattern, context)
            if match.matched:
                logger.info(
                    "rule_match_level1",
                    pattern=error_pattern,
                    rule_id=match.rule_id,
                )
                return match

        # Level 2: Category match
        if error_category:
            match = self._match_level2(error_category, context)
            if match.matched:
                logger.info(
                    "rule_match_level2",
                    category=error_category,
                    rule_id=match.rule_id,
                )
                return match

        # Level 3: Default fallback
        match = self._match_level3(context)
        logger.info("rule_match_level3", rule_id=match.rule_id)
        return match

    def _match_level1(self, error_pattern: str, context: dict[str, Any]) -> RuleMatch:
        """Level 1: Exact error_pattern match."""
        rules = self._pattern_index.get(error_pattern, [])
        for rule in rules:
            if self._check_conditions(rule, context):
                return RuleMatch(
                    matched=True,
                    rule_id=rule.rule_id,
                    rule_name=rule.name,
                    level=1,
                    action=rule.action,
                    parameters=rule.parameters,
                    confidence_adjustment=0.15,  # Exact match boosts confidence
                    is_safe_to_rerun=rule.is_safe_to_rerun,
                    conditions=rule.conditions,
                    justification=f"Exact pattern match: {error_pattern}",
                )
        return RuleMatch(matched=False)

    def _match_level2(self, error_category: str, context: dict[str, Any]) -> RuleMatch:
        """Level 2: Error category match."""
        rules = self._category_index.get(error_category, [])
        for rule in rules:
            if self._check_conditions(rule, context):
                return RuleMatch(
                    matched=True,
                    rule_id=rule.rule_id,
                    rule_name=rule.name,
                    level=2,
                    action=rule.action,
                    parameters=rule.parameters,
                    confidence_adjustment=0.05,  # Category match slight boost
                    is_safe_to_rerun=rule.is_safe_to_rerun,
                    conditions=rule.conditions,
                    justification=f"Category match: {error_category}",
                )
        return RuleMatch(matched=False)

    def _match_level3(self, context: dict[str, Any]) -> RuleMatch:
        """Level 3: Default fallback rule."""
        rule = self._default_rule
        if rule is None:
            return RuleMatch(matched=False)

        return RuleMatch(
            matched=True,
            rule_id=rule.rule_id,
            rule_name=rule.name,
            level=3,
            action=rule.action,
            parameters=rule.parameters,
            confidence_adjustment=-0.1,  # Fallback reduces confidence
            is_safe_to_rerun=False,
            conditions={},
            justification="No specific rule matched, using default",
        )

    def _check_conditions(self, rule: Rule, context: dict[str, Any]) -> bool:
        """Check if rule conditions are met in the given context.

        Conditions support:
        - rule-level min_confidence
        - threshold: {confidence_min, confidence_max}
        - context: {severity, has_code_changes}
        - repair_suggestion: {requires_code_fix}
        """
        # Rule-level confidence gate
        confidence = context.get("confidence", 0.0)
        if confidence < rule.min_confidence:
            return False

        conditions = rule.conditions
        if not conditions:
            return True

        # Check confidence threshold
        threshold = conditions.get("threshold", {})
        confidence = context.get("confidence", 0.0)
        if "confidence_min" in threshold and confidence < threshold["confidence_min"]:
            return False
        if "confidence_max" in threshold and confidence > threshold["confidence_max"]:
            return False

        # Check context conditions
        ctx = conditions.get("context", {})
        if "severity" in ctx and context.get("severity") != ctx["severity"]:
            return False
        if "has_code_changes" in ctx:
            has_changes = bool(context.get("code_changes"))
            if has_changes != ctx["has_code_changes"]:
                return False

        # Check repair suggestion conditions
        repair = conditions.get("repair_suggestion", {})
        if "requires_code_fix" in repair:
            requires_fix = bool(context.get("requires_code_fix"))
            if requires_fix != repair["requires_code_fix"]:
                return False

        return True

    def get_rule(self, rule_id: str) -> Rule | None:
        """Get a rule by ID."""
        return self._rules.get(rule_id)

    def list_rules(self) -> list[Rule]:
        """List all loaded rules."""
        return list(self._rules.values())

    def reload_rules(self, rules: list[Rule]) -> None:
        """Reload all rules atomically."""
        self.load_rules(rules)
