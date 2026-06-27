"""OpenTelemetry initialization module.

Provides singleton-style lazy initialization for OpenTelemetry tracer and
meter providers. Falls back to no-op implementations when the SDK is not
installed or no exporter endpoint is configured.
"""

import threading
from typing import Any

from aegisops.config import get_settings
from aegisops import logger

_settings = get_settings()

# ------------------------------------------------------------------
# 全局单例状态
# ------------------------------------------------------------------
_init_lock = threading.Lock()
_initialized = False
_tracer_provider: Any = None
_meter_provider: Any = None
_tracer: Any = None
_meter: Any = None

# ------------------------------------------------------------------
# 尝试导入 OpenTelemetry 核心组件
# ------------------------------------------------------------------
try:
    from opentelemetry import trace as _trace_api, metrics as _metrics_api
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader

    _OTEL_AVAILABLE = True
except ImportError:
    _OTEL_AVAILABLE = False
    _trace_api = None
    _metrics_api = None
    TracerProvider = None  # type: ignore[misc,assignment]
    BatchSpanProcessor = None  # type: ignore[misc,assignment]
    MeterProvider = None  # type: ignore[misc,assignment]
    PeriodicExportingMetricReader = None  # type: ignore[misc,assignment]

# ------------------------------------------------------------------
# OTLP Exporters (优先 HTTP，回退到 gRPC)
# ------------------------------------------------------------------
try:
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
except ImportError:
    try:
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
    except ImportError:
        OTLPSpanExporter = None  # type: ignore[misc,assignment]

try:
    from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
except ImportError:
    try:
        from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
    except ImportError:
        OTLPMetricExporter = None  # type: ignore[misc,assignment]

# ------------------------------------------------------------------
# Jaeger Exporter (多版本兼容)
# ------------------------------------------------------------------
try:
    from opentelemetry.exporter.jaeger.thrift import JaegerExporter
except ImportError:
    try:
        from opentelemetry.exporter.jaeger.proto.grpc import JaegerExporter
    except ImportError:
        JaegerExporter = None  # type: ignore[misc,assignment]

# ------------------------------------------------------------------
# 类型别名（安装时才有真实类型）
# ------------------------------------------------------------------
try:
    from opentelemetry.trace import Tracer
    from opentelemetry.metrics import Meter
except ImportError:
    Tracer = Any  # type: ignore[misc,assignment]
    Meter = Any  # type: ignore[misc,assignment]


# ------------------------------------------------------------------
# No-op 降级实现
# ------------------------------------------------------------------
class _NoOpSpan:
    """No-op span implementation to avoid NPE when OTel is absent."""

    def set_attribute(self, key: str, value: Any) -> None:
        pass

    def set_attributes(self, attributes: dict[str, Any]) -> None:
        pass

    def record_exception(
        self,
        exception: BaseException,
        attributes: dict[str, Any] | None = None,
        timestamp: Any = None,
        escaped: bool = False,
    ) -> None:
        pass

    def set_status(self, status: Any) -> None:
        pass

    def end(self, end_time: Any = None) -> None:
        pass

    def __enter__(self) -> "_NoOpSpan":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        pass


class _NoOpTracer:
    """No-op tracer when OTel SDK is not installed or not configured."""

    def start_as_current_span(
        self,
        name: str,
        context: Any = None,
        kind: Any = None,
        attributes: dict[str, Any] | None = None,
        links: Any = None,
        start_time: Any = None,
        record_exception: bool = True,
        set_status_on_exception: bool = True,
        end_on_exit: bool = True,
    ) -> _NoOpSpan:
        return _NoOpSpan()

    def start_span(
        self,
        name: str,
        context: Any = None,
        kind: Any = None,
        attributes: dict[str, Any] | None = None,
        links: Any = None,
        start_time: Any = None,
        record_exception: bool = True,
        set_status_on_exception: bool = True,
    ) -> _NoOpSpan:
        return _NoOpSpan()


class _NoOpCounter:
    def add(self, amount: float, attributes: dict[str, Any] | None = None) -> None:
        pass


class _NoOpHistogram:
    def record(self, amount: float, attributes: dict[str, Any] | None = None) -> None:
        pass


class _NoOpGauge:
    def set(self, amount: float, attributes: dict[str, Any] | None = None) -> None:
        pass


class _NoOpMeter:
    """No-op meter when OTel SDK is not installed or not configured."""

    def create_counter(
        self, name: str, unit: str = "", description: str = ""
    ) -> _NoOpCounter:
        return _NoOpCounter()

    def create_histogram(
        self, name: str, unit: str = "", description: str = ""
    ) -> _NoOpHistogram:
        return _NoOpHistogram()

    def create_up_down_counter(
        self, name: str, unit: str = "", description: str = ""
    ) -> _NoOpCounter:
        return _NoOpCounter()

    def create_observable_gauge(
        self,
        name: str,
        callbacks: Any = None,
        unit: str = "",
        description: str = "",
    ) -> _NoOpGauge:
        return _NoOpGauge()


# ------------------------------------------------------------------
# 公共 API
# ------------------------------------------------------------------
def init_observability() -> tuple[Tracer, Meter]:
    """Initialize OpenTelemetry tracer and meter providers.

    根据配置创建 OTLP / Jaeger exporter 并设置全局 Provider。
    仅在首次调用时执行实际初始化，后续调用直接返回缓存的 tracer 和 meter。
    若未配置任何 endpoint 或 SDK 未安装，则返回 NoOp 实例以避免 NPE。

    Returns:
        Tuple of (tracer, meter).
    """
    global _initialized, _tracer_provider, _meter_provider, _tracer, _meter

    if _initialized:
        return _tracer, _meter

    with _init_lock:
        if _initialized:
            return _tracer, _meter

        endpoint = _settings.otel_exporter_endpoint
        jaeger = _settings.jaeger_endpoint

        if not _OTEL_AVAILABLE:
            logger.warning("opentelemetry_sdk_not_installed", action="using_noop")
            _tracer = _NoOpTracer()
            _meter = _NoOpMeter()
            _initialized = True
            return _tracer, _meter

        if not endpoint and not jaeger:
            logger.info("observability_no_endpoint_configured", action="using_noop")
            _tracer = _NoOpTracer()
            _meter = _NoOpMeter()
            _initialized = True
            return _tracer, _meter

        # 创建 TracerProvider 并注册 exporter
        tracer_provider = TracerProvider()
        if endpoint and OTLPSpanExporter is not None:
            otlp_exporter = OTLPSpanExporter(endpoint=endpoint)
            tracer_provider.add_span_processor(BatchSpanProcessor(otlp_exporter))
            logger.info("otel_otlp_exporter_configured", endpoint=endpoint)
        if jaeger and JaegerExporter is not None:
            jaeger_exporter = JaegerExporter(collector_endpoint=jaeger)
            tracer_provider.add_span_processor(BatchSpanProcessor(jaeger_exporter))
            logger.info("otel_jaeger_exporter_configured", endpoint=jaeger)

        _trace_api.set_tracer_provider(tracer_provider)
        _tracer_provider = tracer_provider
        _tracer = tracer_provider.get_tracer("aegisops")

        # 创建 MeterProvider 并注册 OTLP metric exporter
        readers: list[Any] = []
        if endpoint and OTLPMetricExporter is not None:
            metric_exporter = OTLPMetricExporter(endpoint=endpoint)
            readers.append(PeriodicExportingMetricReader(metric_exporter))
            logger.info("otel_otlp_metric_exporter_configured", endpoint=endpoint)

        meter_provider = MeterProvider(metric_readers=readers) if readers else MeterProvider()
        _metrics_api.set_meter_provider(meter_provider)
        _meter_provider = meter_provider
        _meter = meter_provider.get_meter("aegisops")

        _initialized = True
        logger.info("observability_initialized")
        return _tracer, _meter


def get_tracer(name: str) -> Tracer:
    """Get a tracer by name.

    如果 observability 尚未初始化，会自动调用 init_observability()。

    Args:
        name: Tracer name, typically the module or package name.

    Returns:
        A Tracer instance (or NoOpTracer if OTel is unavailable).
    """
    if not _initialized:
        init_observability()
    if _OTEL_AVAILABLE and _tracer_provider is not None:
        return _tracer_provider.get_tracer(name)
    return _tracer if _tracer is not None else _NoOpTracer()


def get_meter(name: str) -> Meter:
    """Get a meter by name.

    如果 observability 尚未初始化，会自动调用 init_observability()。

    Args:
        name: Meter name, typically the module or package name.

    Returns:
        A Meter instance (or NoOpMeter if OTel is unavailable).
    """
    if not _initialized:
        init_observability()
    if _OTEL_AVAILABLE and _meter_provider is not None:
        return _meter_provider.get_meter(name)
    return _meter if _meter is not None else _NoOpMeter()
