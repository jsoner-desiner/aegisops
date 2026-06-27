"""Case library statistics and global aggregation.

Provides cross-project statistics for confidence adjustment
and rule evolution decisions.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from aegisops.db.session import db_session
from aegisops.models import CaseLibrary, Decision
from aegisops.cache.redis import cache_get, cache_set
from aegisops import logger


@dataclass
class CaseStatistics:
    """Statistics for a specific error pattern."""

    error_pattern: str
    total_cases: int = 0
    resolved_cases: int = 0
    unresolved_cases: int = 0
    auto_rerun_count: int = 0
    auto_rerun_success: int = 0
    auto_rerun_failure: int = 0
    manual_rerun_count: int = 0
    manual_rerun_success: int = 0
    escalation_count: int = 0
    avg_resolution_time_minutes: float = 0.0
    success_rate: float = 0.0
    auto_rerun_success_rate: float = 0.0
    is_safe_for_auto: bool = False


class CaseStatsService:
    """Service for computing case library statistics."""

    def __init__(self, cache_ttl_seconds: int = 300) -> None:
        self.cache_ttl = cache_ttl_seconds

    async def get_stats(self, error_pattern: str) -> CaseStatistics:
        """Get statistics for an error pattern.

        Results are cached to avoid repeated database queries.
        """
        # Try cache first
        cache_key = f"case_stats:{error_pattern}"
        cached = await cache_get(cache_key)
        if cached:
            return CaseStatistics(**cached)

        # Compute from database
        stats = await self._compute_stats(error_pattern)

        # Cache result
        await cache_set(
            cache_key,
            {
                "error_pattern": stats.error_pattern,
                "total_cases": stats.total_cases,
                "resolved_cases": stats.resolved_cases,
                "unresolved_cases": stats.unresolved_cases,
                "auto_rerun_count": stats.auto_rerun_count,
                "auto_rerun_success": stats.auto_rerun_success,
                "auto_rerun_failure": stats.auto_rerun_failure,
                "manual_rerun_count": stats.manual_rerun_count,
                "manual_rerun_success": stats.manual_rerun_success,
                "escalation_count": stats.escalation_count,
                "avg_resolution_time_minutes": stats.avg_resolution_time_minutes,
                "success_rate": stats.success_rate,
                "auto_rerun_success_rate": stats.auto_rerun_success_rate,
                "is_safe_for_auto": stats.is_safe_for_auto,
            },
            expire_seconds=self.cache_ttl,
        )

        return stats

    async def _compute_stats(self, error_pattern: str) -> CaseStatistics:
        """Compute statistics from the database."""
        stats = CaseStatistics(error_pattern=error_pattern)

        try:
            async with db_session() as session:
                # Total cases for this pattern
                total_stmt = select(func.count()).where(
                    CaseLibrary.error_pattern == error_pattern
                )
                total_result = await session.execute(total_stmt)
                stats.total_cases = total_result.scalar() or 0

                if stats.total_cases == 0:
                    return stats

                # Resolution counts
                resolved_stmt = select(func.count()).where(
                    and_(
                        CaseLibrary.error_pattern == error_pattern,
                        CaseLibrary.resolved_at.is_not(None),
                    )
                )
                resolved_result = await session.execute(resolved_stmt)
                stats.resolved_cases = resolved_result.scalar() or 0
                stats.unresolved_cases = stats.total_cases - stats.resolved_cases

                # Decision breakdown (join with decisions)
                # Auto reruns
                auto_stmt = select(func.count()).where(
                    and_(
                        CaseLibrary.error_pattern == error_pattern,
                        Decision.action == "rerun",
                    )
                )
                auto_result = await session.execute(auto_stmt)
                stats.auto_rerun_count = auto_result.scalar() or 0

                # Auto rerun success
                auto_success_stmt = select(func.count()).where(
                    and_(
                        CaseLibrary.error_pattern == error_pattern,
                        Decision.action == "rerun",
                        Decision.result == "success",
                    )
                )
                auto_success_result = await session.execute(auto_success_stmt)
                stats.auto_rerun_success = auto_success_result.scalar() or 0
                stats.auto_rerun_failure = (
                    stats.auto_rerun_count - stats.auto_rerun_success
                )

                # Manual reruns
                manual_stmt = select(func.count()).where(
                    and_(
                        CaseLibrary.error_pattern == error_pattern,
                        Decision.action == "rerun_with_approval",
                    )
                )
                manual_result = await session.execute(manual_stmt)
                stats.manual_rerun_count = manual_result.scalar() or 0

                manual_success_stmt = select(func.count()).where(
                    and_(
                        CaseLibrary.error_pattern == error_pattern,
                        Decision.action == "rerun_with_approval",
                        Decision.result == "success",
                    )
                )
                manual_success_result = await session.execute(manual_success_stmt)
                stats.manual_rerun_success = manual_success_result.scalar() or 0

                # Escalations
                escalation_stmt = select(func.count()).where(
                    and_(
                        CaseLibrary.error_pattern == error_pattern,
                        Decision.action == "escalate",
                    )
                )
                escalation_result = await session.execute(escalation_stmt)
                stats.escalation_count = escalation_result.scalar() or 0

                # Calculate rates
                if stats.total_cases > 0:
                    stats.success_rate = stats.resolved_cases / stats.total_cases

                if stats.auto_rerun_count > 0:
                    stats.auto_rerun_success_rate = (
                        stats.auto_rerun_success / stats.auto_rerun_count
                    )

                # Safety threshold: auto-rerun success rate >= 80% and >= 10 cases
                stats.is_safe_for_auto = (
                    stats.auto_rerun_count >= 10
                    and stats.auto_rerun_success_rate >= 0.80
                )

        except Exception as e:
            logger.error("case_stats_compute_failed", error_pattern=error_pattern, error=str(e))

        return stats

    async def get_patterns_needing_review(
        self,
        min_cases: int = 5,
        max_success_rate: float = 0.30,
    ) -> list[str]:
        """Find patterns with low success rates that need rule revision.

        Trigger: Path B of rule evolution (success rate < 30%).
        """
        patterns = []
        try:
            async with db_session() as session:
                stmt = select(CaseLibrary.error_pattern).group_by(
                    CaseLibrary.error_pattern
                ).having(
                    and_(
                        func.count() >= min_cases,
                    )
                )
                result = await session.execute(stmt)
                all_patterns = [row[0] for row in result.all() if row[0]]

                for pattern in all_patterns:
                    stats = await self.get_stats(pattern)
                    if stats.success_rate < max_success_rate:
                        patterns.append(pattern)

        except Exception as e:
            logger.error("patterns_review_failed", error=str(e))

        return patterns

    async def get_unknown_patterns(
        self,
        min_occurrences: int = 3,
    ) -> list[str]:
        """Find unknown patterns that occur frequently.

        Trigger: Path A of rule evolution (new pattern discovery).
        """
        patterns = []
        try:
            async with db_session() as session:
                stmt = select(CaseLibrary.error_pattern).where(
                    CaseLibrary.error_pattern.is_not(None)
                ).group_by(CaseLibrary.error_pattern).having(
                    func.count() >= min_occurrences
                )
                result = await session.execute(stmt)
                patterns = [row[0] for row in result.all() if row[0]]

        except Exception as e:
            logger.error("unknown_patterns_failed", error=str(e))

        return patterns

    async def invalidate_cache(self, error_pattern: str) -> None:
        """Invalidate cache for a specific pattern."""
        from aegisops.cache.redis import cache_delete
        await cache_delete(f"case_stats:{error_pattern}")
