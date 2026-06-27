"""Prometheus metrics exposure and business metrics.

Exports operational metrics using prometheus_client. Falls back to no-op
dummies when prometheus_client is not installed.
"""

from typing import Any

from aegisops import logger

try:
    from prometheus_client import Counter, Histogram, Gauge, generate_latest, CONTENT_TYPE_LATEST
    _PROMETHEUS_AVAILABLE = True
except ImportError:
    _PROMETHEUS_AVAILABLE = False
    Counter = None  # type: ignore[misc,assignment]
    Histogram = None  # type: ignore[misc,assignment]
    Gauge = None  # type: ignore[misc,assignment]
    generate_latest = None  # type: ignore[misc,assignment]
    CONTENT_TYPE_LATEST = "text/plain; version=0.0.4; charset=utf-8"  # type: ignore[misc,assignment]

# ------------------------------------------------------------------
# 业务指标定义
# ------------------------------------------------------------------
if _PROMETHEUS_AVAILABLE:
    alerts_received_total = Counter(
        "aegisops_alerts_received_total",
        "Total number of alerts received.",
        ["source", "severity"],
    )
    diagnosis_duration_seconds = Histogram(
        "aegisops_diagnosis_duration_seconds",
        "Time spent on diagnosis in seconds.",
        buckets=[0.5, 1, 2, 5, 10, 30, 60, 120],
    )
    decision_confidence = Gauge(
        "aegisops_decision_confidence",
        "Current decision confidence score.",
    )
    auto_rerun_success_total = Counter(
        "aegisops_auto_rerun_success_total",
        "Total number of successful auto reruns.",
    )
    auto_rerun_failure_total = Counter(
        "aegisops_auto_rerun_failure_total",
        "Total number of failed auto reruns.",
    )
    pending_approvals = Gauge(
        "aegisops_pending_approvals",
        "Number of pending approval decisions.",
    )
    case_library_size = Gauge(
        "aegisops_case_library_size",
        "Current size of the case library.",
    )
    active_rules = Gauge(
        "aegisops_active_rules",
        "Number of active rules.",
    )
else:
    # prometheus_client 未安装时的降级占位对象
    class _DummyCounter:
        def labels(self, **kwargs: Any) -> "_DummyCounter":
            return self

        def inc(self, amount: float = 1) -> None:
            pass

    class _DummyHistogram:
        def observe(self, amount: float) -> None:
            pass

    class _DummyGauge:
        def set(self, amount: float) -> None:
            pass

    alerts_received_total = _DummyCounter()
    diagnosis_duration_seconds = _DummyHistogram()
    decision_confidence = _DummyGauge()
    auto_rerun_success_total = _DummyCounter()
    auto_rerun_failure_total = _DummyCounter()
    pending_approvals = _DummyGauge()
    case_library_size = _DummyGauge()
    active_rules = _DummyGauge()


# ------------------------------------------------------------------
# 指标记录函数
# ------------------------------------------------------------------
def record_alert_received(source: str, severity: str) -> None:
    """Record an alert reception.

    Args:
        source: Alert source identifier.
        severity: Alert severity level.
    """
    alerts_received_total.labels(source=source, severity=severity).inc()
    logger.debug("metric_alert_received_recorded", source=source, severity=severity)


def record_diagnosis_duration(duration: float) -> None:
    """Record diagnosis duration in seconds.

    Args:
        duration: Diagnosis elapsed time in seconds.
    """
    diagnosis_duration_seconds.observe(duration)
    logger.debug("metric_diagnosis_duration_recorded", duration=duration)


def record_decision_confidence(value: float) -> None:
    """Record current decision confidence.

    Args:
        value: Confidence score (typically 0.0 ~ 1.0).
    """
    decision_confidence.set(value)
    logger.debug("metric_decision_confidence_recorded", value=value)


def record_rerun_result(success: bool) -> None:
    """Record auto rerun result.

    Args:
        success: True if rerun succeeded, False otherwise.
    """
    if success:
        auto_rerun_success_total.inc()
        logger.debug("metric_rerun_success_recorded")
    else:
        auto_rerun_failure_total.inc()
        logger.debug("metric_rerun_failure_recorded")


def update_gauges(pending: int, cases: int, rules: int) -> None:
    """Update gauge metrics in batch.

    Args:
        pending: Number of pending approvals.
        cases: Current case library size.
        rules: Number of active rules.
    """
    pending_approvals.set(pending)
    case_library_size.set(cases)
    active_rules.set(rules)
    logger.debug("metric_gauges_updated", pending=pending, cases=cases, rules=rules)


def get_prometheus_metrics() -> bytes:
    """Return latest Prometheus metrics as bytes.

    Returns:
        Prometheus exposition format metrics as bytes.
        Returns empty bytes if prometheus_client is not installed.
    """
    if _PROMETHEUS_AVAILABLE and generate_latest is not None:
        return generate_latest()
    return b""


def record_metric(name: str, value: float, labels: dict[str, Any] | None = None) -> None:
    """Record a generic metric value.

    提供统一的指标记录入口，根据指标名称分发到对应的记录函数。
    对于未显式支持的名称，直接记录到 decision_confidence Gauge 作为兜底。

    Args:
        name: Metric name or shorthand.
        value: Metric value.
        labels: Optional labels (used by Counter metrics such as alerts).
    """
    if name == "alert_received" and labels is not None:
        record_alert_received(
            labels.get("source", "unknown"), labels.get("severity", "unknown")
        )
    elif name == "diagnosis_duration":
        record_diagnosis_duration(value)
    elif name == "decision_confidence":
        record_decision_confidence(value)
    elif name == "rerun_success":
        record_rerun_result(True)
    elif name == "rerun_failure":
        record_rerun_result(False)
    else:
        record_decision_confidence(value)
        logger.debug("generic_metric_recorded", name=name, value=value)
