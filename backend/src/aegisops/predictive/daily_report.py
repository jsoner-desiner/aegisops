"""Automated daily report generator.

Aggregates alerts, diagnoses, decisions, and service health status
from the past day into a structured Markdown report.
"""

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import func, select

from aegisops import logger
from aegisops.db.session import db_session
from aegisops.models import Alert, Decision, Diagnosis


@dataclass
class DailyReport:
    """Structured daily operations report."""

    date: str = ""
    total_alerts: int = 0
    p0_count: int = 0
    p1_count: int = 0
    resolved_count: int = 0
    auto_rerun_success: int = 0
    auto_rerun_failure: int = 0
    manual_approvals: int = 0
    top_diagnoses: list[dict[str, Any]] = field(default_factory=list)
    health_status: dict[str, str] = field(default_factory=dict)
    markdown: str = ""


class DailyReportGenerator:
    """Generate daily operations reports automatically.

    从数据库汇总前一天（默认 00:00-24:00）的告警、诊断、决策与
    服务健康状态，生成结构化 Markdown 日报，并支持通过通知网关
    自动推送。
    """

    def __init__(self, notification_gateway: Any | None = None) -> None:
        """Initialize report generator.

        Args:
            notification_gateway: 可选的通知网关对象，需实现 async send(message: str) -> None 方法。
        """
        self._notification_gateway = notification_gateway

    async def generate(self, date: datetime | None = None) -> DailyReport:
        """Generate daily report for the specified date.

        Args:
            date: 目标日期，默认为昨天（0点到24点）。

        Returns:
            DailyReport 包含统计数据与生成的 Markdown 内容。
        """
        if date is None:
            date = datetime.utcnow() - timedelta(days=1)

        start_dt = datetime(date.year, date.month, date.day, 0, 0, 0)
        end_dt = start_dt + timedelta(days=1)
        date_str = start_dt.strftime("%Y-%m-%d")

        logger.info("daily_report_generate_start", date=date_str)

        # 1. 告警统计
        total_alerts, p0_count, p1_count, resolved_count = await self._query_alert_stats(
            start_dt, end_dt
        )

        # 2. 诊断报告 Top 10
        top_diagnoses = await self._query_top_diagnoses(start_dt, end_dt, limit=10)

        # 3. 决策结果统计
        auto_rerun_success, auto_rerun_failure, manual_approvals = await self._query_decision_stats(
            start_dt, end_dt
        )

        # 4. API / 服务健康状态（从监控采集，预留接口）
        health_status = await self._query_health_status(start_dt, end_dt)

        report = DailyReport(
            date=date_str,
            total_alerts=total_alerts,
            p0_count=p0_count,
            p1_count=p1_count,
            resolved_count=resolved_count,
            auto_rerun_success=auto_rerun_success,
            auto_rerun_failure=auto_rerun_failure,
            manual_approvals=manual_approvals,
            top_diagnoses=top_diagnoses,
            health_status=health_status,
        )

        # 生成 Markdown
        report.markdown = self._generate_markdown(report)

        # 自动推送
        if self._notification_gateway is not None:
            try:
                await self._notification_gateway.send(report.markdown)
                logger.info("daily_report_sent", date=date_str)
            except Exception as e:
                logger.error("daily_report_send_failed", date=date_str, error=str(e))

        logger.info("daily_report_generate_complete", date=date_str)
        return report

    async def _query_alert_stats(
        self, start_dt: datetime, end_dt: datetime
    ) -> tuple[int, int, int, int]:
        """Query alert statistics for the time range."""
        try:
            async with db_session() as session:
                # 总告警数
                total_stmt = select(func.count()).where(
                    Alert.created_at >= start_dt,
                    Alert.created_at < end_dt,
                )
                total_result = await session.execute(total_stmt)
                total_alerts = total_result.scalar() or 0

                # P0 数
                p0_stmt = select(func.count()).where(
                    Alert.created_at >= start_dt,
                    Alert.created_at < end_dt,
                    Alert.severity == "P0",
                )
                p0_result = await session.execute(p0_stmt)
                p0_count = p0_result.scalar() or 0

                # P1 数
                p1_stmt = select(func.count()).where(
                    Alert.created_at >= start_dt,
                    Alert.created_at < end_dt,
                    Alert.severity == "P1",
                )
                p1_result = await session.execute(p1_stmt)
                p1_count = p1_result.scalar() or 0

                # 已恢复数
                resolved_stmt = select(func.count()).where(
                    Alert.created_at >= start_dt,
                    Alert.created_at < end_dt,
                    Alert.status == "resolved",
                )
                resolved_result = await session.execute(resolved_stmt)
                resolved_count = resolved_result.scalar() or 0

                return total_alerts, p0_count, p1_count, resolved_count
        except Exception as e:
            logger.error("daily_report_alert_stats_failed", error=str(e))
            return 0, 0, 0, 0

    async def _query_top_diagnoses(
        self, start_dt: datetime, end_dt: datetime, limit: int = 10
    ) -> list[dict[str, Any]]:
        """Query top diagnoses for the time range."""
        try:
            async with db_session() as session:
                stmt = (
                    select(Diagnosis)
                    .where(
                        Diagnosis.created_at >= start_dt,
                        Diagnosis.created_at < end_dt,
                    )
                    .order_by(Diagnosis.created_at.desc())
                    .limit(limit)
                )
                result = await session.execute(stmt)
                rows = result.scalars().all()

                diagnoses: list[dict[str, Any]] = []
                for d in rows:
                    diagnoses.append(
                        {
                            "id": d.id,
                            "alert_id": d.alert_id,
                            "error_pattern": d.error_pattern,
                            "error_category": d.error_category,
                            "confidence": float(d.confidence) if d.confidence is not None else None,
                            "severity": d.severity,
                            "root_cause_summary": d.root_cause_summary,
                            "created_at": d.created_at.isoformat() if d.created_at else None,
                        }
                    )
                return diagnoses
        except Exception as e:
            logger.error("daily_report_diagnoses_failed", error=str(e))
            return []

    async def _query_decision_stats(
        self, start_dt: datetime, end_dt: datetime
    ) -> tuple[int, int, int]:
        """Query decision execution statistics for the time range."""
        try:
            async with db_session() as session:
                # 自动重跑成功
                auto_success_stmt = select(func.count()).where(
                    Decision.created_at >= start_dt,
                    Decision.created_at < end_dt,
                    Decision.action == "rerun",
                    Decision.result == "success",
                )
                auto_success_result = await session.execute(auto_success_stmt)
                auto_rerun_success = auto_success_result.scalar() or 0

                # 自动重跑失败
                auto_failure_stmt = select(func.count()).where(
                    Decision.created_at >= start_dt,
                    Decision.created_at < end_dt,
                    Decision.action == "rerun",
                    Decision.result == "failed",
                )
                auto_failure_result = await session.execute(auto_failure_stmt)
                auto_rerun_failure = auto_failure_result.scalar() or 0

                # 人工审批数（包含 rerun_with_approval, fix_code, escalate 等需人工介入的动作）
                manual_stmt = select(func.count()).where(
                    Decision.created_at >= start_dt,
                    Decision.created_at < end_dt,
                    Decision.action.in_(
                        ["rerun_with_approval", "fix_code", "escalate", "investigate"]
                    ),
                )
                manual_result = await session.execute(manual_stmt)
                manual_approvals = manual_result.scalar() or 0

                return auto_rerun_success, auto_rerun_failure, manual_approvals
        except Exception as e:
            logger.error("daily_report_decision_stats_failed", error=str(e))
            return 0, 0, 0

    async def _query_health_status(
        self, start_dt: datetime, end_dt: datetime
    ) -> dict[str, str]:
        """Query API / service health status from monitoring.

        当前为预留接口，实际可对接 monitor 模块的采集数据。
        """
        # TODO: 接入 monitor.collector 或 Prometheus 查询真实健康状态
        return {
            "gateway": "healthy",
            "decision_engine": "healthy",
            "diagnosis_engine": "healthy",
            "execution_dispatcher": "healthy",
            "notification_gateway": "healthy",
        }

    def _generate_markdown(self, report: DailyReport) -> str:
        """Generate Markdown formatted daily report.

        Args:
            report: DailyReport 数据对象。

        Returns:
            Markdown 格式的日报字符串。
        """
        lines: list[str] = []

        lines.append(f"# AegisOps 运维日报 ({report.date})")
        lines.append("")

        # 概览
        lines.append("## 概览")
        lines.append("")
        lines.append(f"- **总告警数**: {report.total_alerts}")
        lines.append(f"- **P0 告警**: {report.p0_count}")
        lines.append(f"- **P1 告警**: {report.p1_count}")
        lines.append(f"- **已恢复**: {report.resolved_count}")
        lines.append("")

        # 自动处理统计
        lines.append("## 自动处理统计")
        lines.append("")
        lines.append(f"- **自动重跑成功**: {report.auto_rerun_success}")
        lines.append(f"- **自动重跑失败**: {report.auto_rerun_failure}")
        lines.append(f"- **人工审批/介入**: {report.manual_approvals}")
        lines.append("")

        # Top 诊断
        lines.append("## Top 诊断报告")
        lines.append("")
        if report.top_diagnoses:
            lines.append("| ID | Alert ID | 错误模式 | 类别 | 置信度 | 严重级别 | 根因摘要 |")
            lines.append("|---|---|---|---|---|---|---|")
            for d in report.top_diagnoses:
                conf = f"{d['confidence']:.2f}" if d["confidence"] is not None else "N/A"
                lines.append(
                    f"| {d['id']} | {d['alert_id']} | {d['error_pattern'] or 'N/A'} | "
                    f"{d['error_category'] or 'N/A'} | {conf} | {d['severity'] or 'N/A'} | "
                    f"{d['root_cause_summary'] or 'N/A'} |"
                )
        else:
            lines.append("当日无诊断记录。")
        lines.append("")

        # 服务健康状态
        lines.append("## 服务健康状态")
        lines.append("")
        for service, status in report.health_status.items():
            icon = "✅" if status == "healthy" else "⚠️"
            lines.append(f"- **{service}**: {icon} {status}")
        lines.append("")

        lines.append("---")
        lines.append("*本报告由 AegisOps 自动生成。*")

        return "\n".join(lines)
