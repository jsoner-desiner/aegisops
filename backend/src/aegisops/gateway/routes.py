"""FastAPI API routes for AegisOps.

Provides RESTful endpoints for alerts, diagnoses, decisions, cases, rules,
and dashboard metrics.
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket
from sqlalchemy import select, desc, func
from sqlalchemy.ext.asyncio import AsyncSession

from aegisops.db.session import db_session
from aegisops.models import Alert, Diagnosis, Decision, CaseLibrary, Rule, AuditLog

router = APIRouter(prefix="/api/v1")


# ---------------------------------------------------------------------------
# Alert Routes
# ---------------------------------------------------------------------------

@router.post("/alerts", response_model=dict[str, Any])
async def create_alert(alert_data: dict[str, Any]) -> dict[str, Any]:
    """Receive an external alert push.

    Used by monitoring systems to push alerts directly to AegisOps.
    """
    async with db_session() as session:
        alert = Alert(
            alert_id=alert_data["alert_id"],
            source=alert_data["source"],
            instance_id=alert_data["instance_id"],
            project_space=alert_data.get("project_space"),
            severity=alert_data.get("severity", "P2"),
            status="open",
            raw_payload=alert_data.get("raw_payload"),
        )
        session.add(alert)
        await session.commit()
        return {"id": alert.id, "alert_id": alert.alert_id, "status": "created"}


@router.get("/alerts")
async def list_alerts(
    source: str | None = None,
    status: str | None = None,
    severity: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    """List alerts with filtering and pagination."""
    async with db_session() as session:
        stmt = select(Alert).order_by(desc(Alert.created_at))

        if source:
            stmt = stmt.where(Alert.source == source)
        if status:
            stmt = stmt.where(Alert.status == status)
        if severity:
            stmt = stmt.where(Alert.severity == severity)

        total_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await session.execute(total_stmt)
        total = total_result.scalar() or 0

        stmt = stmt.offset(offset).limit(limit)
        result = await session.execute(stmt)
        alerts = result.scalars().all()

        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": [
                {
                    "id": a.id,
                    "alert_id": a.alert_id,
                    "source": a.source,
                    "instance_id": a.instance_id,
                    "project_space": a.project_space,
                    "severity": a.severity,
                    "status": a.status,
                    "created_at": a.created_at.isoformat() if a.created_at else None,
                }
                for a in alerts
            ],
        }


@router.get("/alerts/{alert_id}")
async def get_alert(alert_id: str) -> dict[str, Any]:
    """Get alert details by alert_id."""
    async with db_session() as session:
        stmt = select(Alert).where(Alert.alert_id == alert_id)
        result = await session.execute(stmt)
        alert = result.scalar_one_or_none()

        if alert is None:
            raise HTTPException(status_code=404, detail="Alert not found")

        return {
            "id": alert.id,
            "alert_id": alert.alert_id,
            "source": alert.source,
            "instance_id": alert.instance_id,
            "project_space": alert.project_space,
            "severity": alert.severity,
            "status": alert.status,
            "raw_payload": alert.raw_payload,
            "created_at": alert.created_at.isoformat() if alert.created_at else None,
            "resolved_at": alert.resolved_at.isoformat() if alert.resolved_at else None,
        }


# ---------------------------------------------------------------------------
# Diagnosis Routes
# ---------------------------------------------------------------------------

@router.get("/diagnoses/{diagnosis_id}")
async def get_diagnosis(diagnosis_id: int) -> dict[str, Any]:
    """Get diagnosis details."""
    async with db_session() as session:
        stmt = select(Diagnosis).where(Diagnosis.id == diagnosis_id)
        result = await session.execute(stmt)
        diag = result.scalar_one_or_none()

        if diag is None:
            raise HTTPException(status_code=404, detail="Diagnosis not found")

        return {
            "id": diag.id,
            "alert_id": diag.alert_id,
            "error_pattern": diag.error_pattern,
            "error_category": diag.error_category,
            "confidence": float(diag.confidence) if diag.confidence else None,
            "severity": diag.severity,
            "root_cause_summary": diag.root_cause_summary,
            "evidence": diag.evidence,
            "context": diag.context,
            "conclusion_json": diag.conclusion_json,
            "created_at": diag.created_at.isoformat() if diag.created_at else None,
        }


@router.get("/diagnoses/{diagnosis_id}/report")
async def get_diagnosis_report(diagnosis_id: int) -> dict[str, Any]:
    """Get diagnosis report in Markdown format."""
    async with db_session() as session:
        stmt = select(Diagnosis).where(Diagnosis.id == diagnosis_id)
        result = await session.execute(stmt)
        diag = result.scalar_one_or_none()

        if diag is None:
            raise HTTPException(status_code=404, detail="Diagnosis not found")

        return {
            "diagnosis_id": diagnosis_id,
            "report_markdown": diag.report_markdown or "# No report generated",
        }


# ---------------------------------------------------------------------------
# Decision Routes
# ---------------------------------------------------------------------------

@router.get("/decisions")
async def list_decisions(
    action: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    """List decisions with filtering and pagination."""
    async with db_session() as session:
        stmt = select(Decision).order_by(desc(Decision.created_at))

        if action:
            stmt = stmt.where(Decision.action == action)

        total_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await session.execute(total_stmt)
        total = total_result.scalar() or 0

        stmt = stmt.offset(offset).limit(limit)
        result = await session.execute(stmt)
        decisions = result.scalars().all()

        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": [
                {
                    "id": d.id,
                    "diagnosis_id": d.diagnosis_id,
                    "action": d.action,
                    "parameters": d.parameters,
                    "adjusted_confidence": (
                        float(d.adjusted_confidence) if d.adjusted_confidence else None
                    ),
                    "matched_rule": d.matched_rule,
                    "rule_level": d.rule_level,
                    "executed_at": d.executed_at.isoformat() if d.executed_at else None,
                    "executed_by": d.executed_by,
                    "result": d.result,
                    "result_detail": d.result_detail,
                    "created_at": d.created_at.isoformat() if d.created_at else None,
                }
                for d in decisions
            ],
        }


@router.post("/decisions/{decision_id}/approve")
async def approve_decision(
    decision_id: int,
    body: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Approve or reject a pending decision via human callback.

    Request body:
        approved (bool): True to approve, False to reject.
        approver (str): Identifier of the approving user.
    """
    body = body or {}
    approved = body.get("approved", True)
    approver = body.get("approver", "unknown_user")

    try:
        from aegisops.execution.dispatcher import ExecutionDispatcher

        # 使用全局 dispatcher 实例处理审批回调
        dispatcher = _get_dispatcher()
        result = await dispatcher.handle_approval(
            decision_id=decision_id,
            approved=approved,
            approver=approver,
        )
        return {
            "decision_id": decision_id,
            "approved": approved,
            "approver": approver,
            "execution_success": result.success,
            "execution_error": result.error,
            "execution_time_ms": result.execution_time_ms,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/decisions/{decision_id}/execute")
async def execute_decision(decision_id: int) -> dict[str, Any]:
    """Manually trigger execution for a decision."""
    async with db_session() as session:
        stmt = select(Decision).where(Decision.id == decision_id)
        result = await session.execute(stmt)
        decision = result.scalar_one_or_none()

        if decision is None:
            raise HTTPException(status_code=404, detail="Decision not found")

        decision.result = "executed"
        await session.commit()
        return {"decision_id": decision_id, "status": "executed"}


# ---------------------------------------------------------------------------
# Global dispatcher singleton
# ---------------------------------------------------------------------------

_dispatcher_instance: "ExecutionDispatcher | None" = None


def _get_dispatcher() -> "ExecutionDispatcher":
    """Get or create global ExecutionDispatcher singleton."""
    global _dispatcher_instance
    if _dispatcher_instance is None:
        from aegisops.execution.dispatcher import ExecutionDispatcher

        _dispatcher_instance = ExecutionDispatcher()

    return _dispatcher_instance


# ---------------------------------------------------------------------------
# Case Library Routes
# ---------------------------------------------------------------------------

@router.get("/cases")
async def list_cases(
    error_pattern: str | None = None,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    """List cases from the case library."""
    async with db_session() as session:
        stmt = select(CaseLibrary).order_by(desc(CaseLibrary.created_at))

        if error_pattern:
            stmt = stmt.where(CaseLibrary.error_pattern == error_pattern)

        total_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await session.execute(total_stmt)
        total = total_result.scalar() or 0

        stmt = stmt.offset(offset).limit(limit)
        result = await session.execute(stmt)
        cases = result.scalars().all()

        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": [
                {
                    "id": c.id,
                    "error_pattern": c.error_pattern,
                    "error_category": c.error_category,
                    "resolution": c.resolution,
                    "resolved_at": c.resolved_at.isoformat() if c.resolved_at else None,
                    "created_at": c.created_at.isoformat() if c.created_at else None,
                }
                for c in cases
            ],
        }


# ---------------------------------------------------------------------------
# Rule Routes
# ---------------------------------------------------------------------------

@router.get("/rules")
async def list_rules(
    status: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    """List rules from the rule library."""
    async with db_session() as session:
        stmt = select(Rule).order_by(desc(Rule.updated_at))

        if status:
            stmt = stmt.where(Rule.status == status)

        total_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await session.execute(total_stmt)
        total = total_result.scalar() or 0

        stmt = stmt.offset(offset).limit(limit)
        result = await session.execute(stmt)
        rules = result.scalars().all()

        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": [
                {
                    "id": r.id,
                    "rule_id": r.rule_id,
                    "name": r.name,
                    "error_pattern": r.error_pattern,
                    "error_category": r.error_category,
                    "version": r.version,
                    "is_safe_to_rerun": r.is_safe_to_rerun,
                    "min_confidence": float(r.min_confidence),
                    "status": r.status,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                    "updated_at": r.updated_at.isoformat() if r.updated_at else None,
                }
                for r in rules
            ],
        }


@router.post("/rules")
async def create_rule(rule_data: dict[str, Any]) -> dict[str, Any]:
    """Create a new rule."""
    async with db_session() as session:
        rule = Rule(
            rule_id=rule_data["rule_id"],
            name=rule_data["name"],
            error_pattern=rule_data.get("error_pattern"),
            error_category=rule_data.get("error_category"),
            rule_yaml=rule_data["rule_yaml"],
            is_safe_to_rerun=rule_data.get("is_safe_to_rerun", False),
            min_confidence=rule_data.get("min_confidence", 0.70),
            status="active",
        )
        session.add(rule)
        await session.commit()
        return {"id": rule.id, "rule_id": rule.rule_id, "status": "created"}


@router.put("/rules/{rule_id}")
async def update_rule(rule_id: str, rule_data: dict[str, Any]) -> dict[str, Any]:
    """Update an existing rule."""
    async with db_session() as session:
        stmt = select(Rule).where(Rule.rule_id == rule_id)
        result = await session.execute(stmt)
        rule = result.scalar_one_or_none()

        if rule is None:
            raise HTTPException(status_code=404, detail="Rule not found")

        if "name" in rule_data:
            rule.name = rule_data["name"]
        if "rule_yaml" in rule_data:
            rule.rule_yaml = rule_data["rule_yaml"]
        if "is_safe_to_rerun" in rule_data:
            rule.is_safe_to_rerun = rule_data["is_safe_to_rerun"]
        if "min_confidence" in rule_data:
            rule.min_confidence = rule_data["min_confidence"]
        if "status" in rule_data:
            rule.status = rule_data["status"]

        rule.version += 1
        await session.commit()
        return {"rule_id": rule_id, "version": rule.version, "status": "updated"}


# ---------------------------------------------------------------------------
# Audit Log Routes
# ---------------------------------------------------------------------------

@router.get("/audit-logs")
async def list_audit_logs(
    actor_id: str | None = None,
    action: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
) -> dict[str, Any]:
    """List audit logs with filtering."""
    async with db_session() as session:
        stmt = select(AuditLog).order_by(desc(AuditLog.created_at))

        if actor_id:
            stmt = stmt.where(AuditLog.actor_id == actor_id)
        if action:
            stmt = stmt.where(AuditLog.action == action)

        total_stmt = select(func.count()).select_from(stmt.subquery())
        total_result = await session.execute(total_stmt)
        total = total_result.scalar() or 0

        stmt = stmt.offset(offset).limit(limit)
        result = await session.execute(stmt)
        logs = result.scalars().all()

        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "items": [
                {
                    "id": log.id,
                    "actor_type": log.actor_type,
                    "actor_id": log.actor_id,
                    "action": log.action,
                    "resource_type": log.resource_type,
                    "resource_id": log.resource_id,
                    "details": log.details,
                    "created_at": log.created_at.isoformat() if log.created_at else None,
                }
                for log in logs
            ],
        }


# ---------------------------------------------------------------------------
# Dashboard Routes
# ---------------------------------------------------------------------------

@router.get("/dashboard/metrics")
async def get_dashboard_metrics() -> dict[str, Any]:
    """Get dashboard overview metrics."""
    async with db_session() as session:
        # Total alerts today
        from datetime import datetime, timedelta, timezone

        today = datetime.now(tz=timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)

        total_alerts_stmt = select(func.count()).where(Alert.created_at >= today)
        total_result = await session.execute(total_alerts_stmt)
        total_alerts = total_result.scalar() or 0

        # Open alerts
        open_stmt = select(func.count()).where(Alert.status == "open")
        open_result = await session.execute(open_stmt)
        open_alerts = open_result.scalar() or 0

        # Resolved today
        resolved_stmt = select(func.count()).where(
            Alert.status == "resolved",
            Alert.resolved_at >= today,
        )
        resolved_result = await session.execute(resolved_stmt)
        resolved_alerts = resolved_result.scalar() or 0

        # Auto-rerun rate
        auto_decisions_stmt = select(func.count()).where(
            Decision.action == "rerun",
            Decision.created_at >= today,
        )
        auto_result = await session.execute(auto_decisions_stmt)
        auto_count = auto_result.scalar() or 0

        auto_success_stmt = select(func.count()).where(
            Decision.action == "rerun",
            Decision.result == "success",
            Decision.created_at >= today,
        )
        auto_success_result = await session.execute(auto_success_stmt)
        auto_success = auto_success_result.scalar() or 0

        auto_rate = (auto_success / auto_count * 100) if auto_count > 0 else 0

        return {
            "today": {
                "total_alerts": total_alerts,
                "open_alerts": open_alerts,
                "resolved_alerts": resolved_alerts,
                "auto_rerun_count": auto_count,
                "auto_rerun_success": auto_success,
                "auto_rerun_rate": round(auto_rate, 2),
            },
            "timestamp": datetime.now(tz=timezone.utc).isoformat(),
        }
