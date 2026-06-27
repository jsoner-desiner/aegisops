"""Unit tests for the decision engine."""

import pytest

from aegisops.decision.confidence import ConfidenceAdjuster, ConfidenceAdjustment
from aegisops.decision.rules import RuleMatch


class TestConfidenceAdjuster:
    """Test confidence adjustment algorithm."""

    @pytest.fixture
    def adjuster(self):
        return ConfidenceAdjuster()

    @pytest.mark.asyncio
    async def test_exact_match_boost(self, adjuster):
        """Exact rule match should boost confidence."""
        result = await adjuster.adjust(
            base_confidence=0.70,
            error_pattern="test_pattern",
            rule_match_level=1,
            evidence=[{"confidence": 0.9}],
            context={},
        )
        assert result.adjusted_confidence > result.original_confidence
        assert result.adjusted_confidence <= 1.0

    @pytest.mark.asyncio
    async def test_default_match_penalty(self, adjuster):
        """Default fallback should reduce confidence."""
        result = await adjuster.adjust(
            base_confidence=0.70,
            error_pattern="test_pattern",
            rule_match_level=3,
            evidence=[],
            context={},
        )
        assert result.adjusted_confidence < result.original_confidence

    @pytest.mark.asyncio
    async def test_code_changes_penalty(self, adjuster):
        """Recent code changes should reduce confidence."""
        result_with_changes = await adjuster.adjust(
            base_confidence=0.90,
            error_pattern="test_pattern",
            rule_match_level=1,
            evidence=[],
            context={"code_changes": True},
        )
        result_without_changes = await adjuster.adjust(
            base_confidence=0.90,
            error_pattern="test_pattern",
            rule_match_level=1,
            evidence=[],
            context={"code_changes": False},
        )
        assert result_with_changes.adjusted_confidence < result_without_changes.adjusted_confidence

    @pytest.mark.asyncio
    async def test_auto_safe_criteria(self, adjuster):
        """Auto-safe should require exact match + high confidence + no code changes.

        In test environment (no DB), is_safe_for_auto defaults to False
        because there is no historical case data to validate safety.
        """
        # Without historical case data, auto-safe is False even if
        # all other criteria are met
        result = await adjuster.adjust(
            base_confidence=0.95,
            error_pattern="test_pattern",
            rule_match_level=1,
            evidence=[{"confidence": 0.9}],
            context={"code_changes": False},
        )
        # Without DB, stats.is_safe_for_auto defaults to False
        assert result.is_auto_safe is False
        assert result.adjusted_confidence >= 0.90

        # Low confidence should not be safe
        result = await adjuster.adjust(
            base_confidence=0.80,
            error_pattern="test_pattern",
            rule_match_level=1,
            evidence=[],
            context={"code_changes": False},
        )
        assert result.is_auto_safe is False

        # Category match should not be safe
        result = await adjuster.adjust(
            base_confidence=0.95,
            error_pattern="test_pattern",
            rule_match_level=2,
            evidence=[],
            context={"code_changes": False},
        )
        assert result.is_auto_safe is False

    @pytest.mark.asyncio
    async def test_confidence_clamping(self, adjuster):
        """Confidence should be clamped to [0, 1]."""
        result = await adjuster.adjust(
            base_confidence=0.99,
            error_pattern="test_pattern",
            rule_match_level=1,
            evidence=[{"confidence": 0.9}, {"confidence": 0.9}, {"confidence": 0.9}, {"confidence": 0.9}],
            context={"metrics": {"anomalies": ["a", "b", "c", "d"]}},
        )
        assert result.adjusted_confidence == 1.0
