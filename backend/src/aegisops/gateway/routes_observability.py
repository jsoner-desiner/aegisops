"""Observability routes for metrics, health, and readiness probes."""

from datetime import datetime, timezone
from json import dumps as json_dumps

from fastapi import APIRouter, Response
from sqlalchemy import text

from aegisops import __version__
from aegisops.cache.redis import cache_get
from aegisops.db.session import db_session
from aegisops.messaging.kafka import get_kafka_client
from aegisops.observability.metrics import get_prometheus_metrics, CONTENT_TYPE_LATEST

router = APIRouter(prefix="/api/v1")


@router.get("/metrics")
async def metrics() -> Response:
    """Prometheus metrics scrape endpoint.

    Returns metrics in Prometheus exposition format for scraping by Prometheus server.
    """
    # 调用 Prometheus 指标收集函数获取原始指标数据
    metrics_data = get_prometheus_metrics()
    return Response(content=metrics_data, media_type=CONTENT_TYPE_LATEST)


@router.get("/health")
async def health() -> Response:
    """System health check endpoint.

    Performs connectivity checks against core dependencies and returns
    an overall health status: healthy, degraded, or unhealthy.
    """
    checks: dict[str, str] = {}
    overall_status = "healthy"

    # 数据库连通性检查
    try:
        async with db_session() as session:
            await session.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception:
        checks["database"] = "error"
        overall_status = "unhealthy"

    # Redis 连通性检查
    try:
        await cache_get("__health_check__")
        checks["redis"] = "ok"
    except Exception:
        checks["redis"] = "error"
        if overall_status == "healthy":
            overall_status = "degraded"

    # Kafka 连通性检查
    try:
        await get_kafka_client()
        checks["kafka"] = "ok"
    except Exception:
        checks["kafka"] = "error"
        if overall_status == "healthy":
            overall_status = "degraded"

    body = {
        "status": overall_status,
        "checks": checks,
        "timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "version": __version__,
    }

    return Response(content=json_dumps(body), media_type="application/json")


@router.get("/ready")
async def ready() -> Response:
    """Kubernetes readiness probe endpoint.

    Only checks database connectivity. Returns HTTP 200 when ready,
    otherwise HTTP 503.
    """
    try:
        async with db_session() as session:
            await session.execute(text("SELECT 1"))
        return Response(
            content=json_dumps({"status": "ready"}),
            media_type="application/json",
            status_code=200,
        )
    except Exception:
        return Response(
            content=json_dumps({"status": "not_ready"}),
            media_type="application/json",
            status_code=503,
        )
