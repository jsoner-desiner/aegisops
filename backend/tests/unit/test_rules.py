"""Unit tests for the rule engine."""

import pytest

from aegisops.decision.rules import Rule, RuleEngine, RuleMatch


class TestRuleEngine:
    """Test cases for RuleEngine three-level matching."""

    @pytest.fixture
    def engine(self, sample_rules):
        """Create a RuleEngine with sample rules."""
        rules = [Rule(**r) for r in sample_rules]
        engine = RuleEngine()
        engine.load_rules(rules)
        return engine

    @pytest.mark.asyncio
    async def test_level1_exact_match(self, engine):
        """Level 1: Exact error_pattern match should return the specific rule."""
        match = await engine.match(
            error_pattern="cupid_resource_insufficient",
            error_category="infrastructure",
            context={"confidence": 0.8},
        )
        assert match.matched is True
        assert match.level == 1
        assert match.rule_id == "cupid_resource"
        assert match.action == "rerun"
        assert match.confidence_adjustment == 0.15

    @pytest.mark.asyncio
    async def test_level2_category_match(self, engine):
        """Level 2: Category match when no exact pattern match."""
        match = await engine.match(
            error_pattern="unknown_pattern",
            error_category="infrastructure",
            context={"confidence": 0.8},
        )
        assert match.matched is True
        assert match.level == 2
        # cupid_resource 也注册在 infrastructure category 中，会先匹配到它
        assert match.rule_id in ("cupid_resource", "infrastructure_default")
        assert match.confidence_adjustment == 0.05

    @pytest.mark.asyncio
    async def test_level3_default_fallback(self, engine):
        """Level 3: Default fallback when nothing else matches."""
        match = await engine.match(
            error_pattern=None,
            error_category="unknown_category",
            context={"confidence": 0.5},
        )
        assert match.matched is True
        assert match.level == 3
        assert match.rule_id == "_default"
        assert match.action == "escalate"
        assert match.confidence_adjustment == -0.10

    @pytest.mark.asyncio
    async def test_min_confidence_filter(self, engine):
        """Rules with min_confidence should be skipped if confidence too low."""
        match = await engine.match(
            error_pattern="sql_syntax_error",
            error_category="sql",
            context={"confidence": 0.5},
        )
        # sql_syntax rule requires min_confidence 0.8, so confidence 0.5 fails
        # Falls through: Level 2 sql category has no other rules, so goes to default
        assert match.rule_id == "_default"
        assert match.action == "escalate"

    @pytest.mark.asyncio
    async def test_context_condition_severity(self, engine):
        """Context conditions should filter rules."""
        # Add a rule with severity condition
        rule_with_condition = Rule(
            rule_id="p0_only",
            name="P0 Only Rule",
            error_pattern="critical_error",
            action="escalate",
            conditions={"context": {"severity": "P0"}},
        )
        engine.load_rules([rule_with_condition])

        # P0 should match
        match = await engine.match(
            error_pattern="critical_error",
            error_category=None,
            context={"confidence": 0.9, "severity": "P0"},
        )
        assert match.rule_id == "p0_only"

        # P1 should not match, fall to default
        match = await engine.match(
            error_pattern="critical_error",
            error_category=None,
            context={"confidence": 0.9, "severity": "P1"},
        )
        assert match.rule_id == "_default"


class TestRule:
    """Test cases for Rule dataclass."""

    def test_rule_creation(self):
        """Rule should be created with correct defaults."""
        rule = Rule(rule_id="test", name="Test Rule")
        assert rule.action == "escalate"
        assert rule.min_confidence == 0.7
        assert rule.is_safe_to_rerun is False

    def test_rule_yaml_roundtrip(self):
        """Rule should serialize and deserialize correctly."""
        original = Rule(
            rule_id="test",
            name="Test Rule",
            error_pattern="test_pattern",
            action="rerun",
            parameters={"retries": 3},
        )
        yaml_str = original.to_yaml()
        restored = Rule.from_yaml("test", yaml_str)
        assert restored.name == original.name
        assert restored.action == original.action
        assert restored.error_pattern == original.error_pattern
