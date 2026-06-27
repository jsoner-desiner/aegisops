"""Confidence adjustment algorithm.

Adjusts diagnosis confidence based on historical case statistics
and contextual factors.
"""

from dataclasses import dataclass
from typing import Any

from aegisops.decision.case_stats import CaseStatsService, CaseStatistics
from aegisops import logger


@dataclass
class ConfidenceAdjustment:
    """Result of confidence adjustment."""

    original_confidence: float
    adjusted_confidence: float
    adjustments: list[dict[str, Any]]
    is_auto_safe: bool = False


class ConfidenceAdjuster:
    """Adjusts confidence scores based on multiple factors.

    Factors:
    - Historical success rate (case library)
    - Rule match level (exact > category > default)
    - Evidence quality
    - Recent failure trends
    - Code change presence
    """

    def __init__(self) -> None:
        self._case_service = CaseStatsService()

    async def adjust(
        self,
        base_confidence: float,
        error_pattern: str | None,
        rule_match_level: int,
        evidence: list[dict[str, Any]],
        context: dict[str, Any],
    ) -> ConfidenceAdjustment:
        """Calculate adjusted confidence.

        Args:
            base_confidence: Initial confidence from diagnosis
            error_pattern: Identified error pattern
            rule_match_level: 1=exact, 2=category, 3=default
            evidence: List of evidence items with confidence scores
            context: Additional context (code_changes, metrics, etc.)

        Returns:
            ConfidenceAdjustment with final score and breakdown
        """
        adjustments = []
        confidence = base_confidence

        # Factor 1: Historical success rate
        if error_pattern:
            stats = await self._case_service.get_stats(error_pattern)
            hist_adjustment = self._historical_adjustment(stats)
            confidence += hist_adjustment
            adjustments.append(
                {
                    "factor": "historical_success_rate",
                    "value": stats.success_rate,
                    "adjustment": hist_adjustment,
                }
            )

        # Factor 2: Rule match level
        level_adjustment = self._rule_level_adjustment(rule_match_level)
        confidence += level_adjustment
        adjustments.append(
            {
                "factor": "rule_match_level",
                "value": rule_match_level,
                "adjustment": level_adjustment,
            }
        )

        # Factor 3: Evidence quality
        evidence_adjustment = self._evidence_adjustment(evidence)
        confidence += evidence_adjustment
        adjustments.append(
            {
                "factor": "evidence_quality",
                "value": len(evidence),
                "adjustment": evidence_adjustment,
            }
        )

        # Factor 4: Code changes penalty
        if context.get("code_changes"):
            code_penalty = -0.15
            confidence += code_penalty
            adjustments.append(
                {
                    "factor": "recent_code_changes",
                    "value": True,
                    "adjustment": code_penalty,
                }
            )

        # Factor 5: Metric anomaly bonus
        metrics = context.get("metrics", {})
        if metrics.get("anomalies"):
            anomaly_bonus = min(len(metrics["anomalies"]) * 0.03, 0.1)
            confidence += anomaly_bonus
            adjustments.append(
                {
                    "factor": "metric_anomalies",
                    "value": len(metrics["anomalies"]),
                    "adjustment": anomaly_bonus,
                }
            )

        # Clamp to [0, 1]
        confidence = max(0.0, min(1.0, confidence))

        # Determine if safe for auto-action
        is_auto_safe = self._is_auto_safe(
            confidence, rule_match_level, context, stats if error_pattern else None
        )

        logger.info(
            "confidence_adjusted",
            original=base_confidence,
            adjusted=confidence,
            pattern=error_pattern,
            auto_safe=is_auto_safe,
        )

        return ConfidenceAdjustment(
            original_confidence=base_confidence,
            adjusted_confidence=confidence,
            adjustments=adjustments,
            is_auto_safe=is_auto_safe,
        )

    def _historical_adjustment(self, stats: CaseStatistics) -> float:
        """Calculate adjustment based on historical success rate.

        High success rate (>80%): +0.10
        Medium success rate (50-80%): +0.05
        Low success rate (<50%): -0.10
        No history: 0
        """
        if stats.total_cases == 0:
            return 0.0

        if stats.success_rate >= 0.80:
            return 0.10
        elif stats.success_rate >= 0.50:
            return 0.05
        else:
            return -0.10

    def _rule_level_adjustment(self, level: int) -> float:
        """Calculate adjustment based on rule match level.

        Level 1 (exact): +0.15
        Level 2 (category): +0.05
        Level 3 (default): -0.10
        """
        return {1: 0.15, 2: 0.05, 3: -0.10}.get(level, 0.0)

    def _evidence_adjustment(self, evidence: list[dict[str, Any]]) -> float:
        """Calculate adjustment based on evidence quality.

        High-confidence evidence (>0.8): +0.03 each, max +0.12
        Medium-confidence evidence (0.5-0.8): +0.01 each, max +0.05
        """
        high_conf = sum(1 for e in evidence if e.get("confidence", 0) > 0.8)
        med_conf = sum(1 for e in evidence if 0.5 <= e.get("confidence", 0) <= 0.8)

        return min(high_conf * 0.03, 0.12) + min(med_conf * 0.01, 0.05)

    def _is_auto_safe(
        self,
        confidence: float,
        rule_level: int,
        context: dict[str, Any],
        stats: CaseStatistics | None,
    ) -> bool:
        """Determine if automatic action is safe.

        Criteria:
        - Confidence >= 0.90
        - Rule match level == 1 (exact)
        - Historical auto-rerun success rate >= 80% (if available)
        - No recent code changes
        - Not a data-related error
        """
        if confidence < 0.90:
            return False

        if rule_level != 1:
            return False

        if context.get("code_changes"):
            return False

        if stats and not stats.is_safe_for_auto:
            return False

        error_category = context.get("error_category", "")
        if error_category in ("data", "udf"):
            return False

        return True
