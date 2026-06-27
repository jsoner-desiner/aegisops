"""Observability module for AegisOps."""

from aegisops.observability.otel import init_observability, get_tracer, get_meter
from aegisops.observability.tracing import trace_span
from aegisops.observability.metrics import record_metric

__all__ = [
    "init_observability",
    "get_tracer",
    "get_meter",
    "trace_span",
    "record_metric",
]
