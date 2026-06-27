"""Distributed tracing decorators and GenAI semantic conventions.

Provides decorators for creating OpenTelemetry spans around function calls,
including specialized support for Agent/LLM invocations following the
OpenTelemetry GenAI Semantic Conventions.

If the OpenTelemetry SDK is not installed, decorators degrade gracefully
by using no-op tracers obtained from the otel module.
"""

import asyncio
import functools
import time
from typing import Any, Callable, TypeVar

from aegisops import logger
from aegisops.config import get_settings

try:
    from opentelemetry.trace import Status, StatusCode
    _OTEL_TRACE_AVAILABLE = True
except ImportError:
    _OTEL_TRACE_AVAILABLE = False
    Status = None  # type: ignore[misc,assignment]
    StatusCode = None  # type: ignore[misc,assignment]

from aegisops.observability.otel import get_tracer

F = TypeVar("F", bound=Callable[..., Any])


# ------------------------------------------------------------------
# trace_span
# ------------------------------------------------------------------
def trace_span(name: str, attributes: dict[str, Any] | None = None) -> Callable[[F], F]:
    """Decorator to trace a function execution with a span.

    为被装饰函数创建一个 OpenTelemetry span，支持同步和异步函数。
    异常发生时会自动记录 exception event 并设置 span 状态为 ERROR。

    Args:
        name: Span name.
        attributes: Optional initial span attributes.
    """
    def decorator(func: F) -> F:
        tracer = get_tracer("aegisops.tracing")
        is_async = asyncio.iscoroutinefunction(func)

        if is_async:
            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                with tracer.start_as_current_span(name) as span:
                    if attributes:
                        span.set_attributes(attributes)
                    try:
                        return await func(*args, **kwargs)
                    except Exception as exc:
                        span.record_exception(exc)
                        if _OTEL_TRACE_AVAILABLE and Status is not None:
                            span.set_status(Status(StatusCode.ERROR, str(exc)))
                        raise

            return async_wrapper  # type: ignore[return-value]

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            with tracer.start_as_current_span(name) as span:
                if attributes:
                    span.set_attributes(attributes)
                try:
                    return func(*args, **kwargs)
                except Exception as exc:
                    span.record_exception(exc)
                    if _OTEL_TRACE_AVAILABLE and Status is not None:
                        span.set_status(Status(StatusCode.ERROR, str(exc)))
                    raise

        return sync_wrapper  # type: ignore[return-value]

    return decorator


# ------------------------------------------------------------------
# trace_agent_call
# ------------------------------------------------------------------
def trace_agent_call(agent_name: str, skill_name: str | None = None) -> Callable[[F], F]:
    """Decorator to trace agent calls with GenAI semantic conventions.

    专为 Agent / LLM 调用设计，遵循 OpenTelemetry GenAI Semantic Conventions：
    - gen_ai.system
    - gen_ai.request.model
    - gen_ai.usage.input_tokens
    - gen_ai.usage.output_tokens
    - gen_ai.response.finish_reason

    同时记录 LLM 调用耗时（llm.duration_ms）与模型名称。

    Args:
        agent_name: Name of the agent / LLM provider being invoked.
        skill_name: Optional skill name.
    """
    def decorator(func: F) -> F:
        tracer = get_tracer("aegisops.tracing")
        settings = get_settings()
        is_async = asyncio.iscoroutinefunction(func)

        span_name = f"agent.{agent_name}"
        if skill_name:
            span_name = f"{span_name}.{skill_name}"

        def _set_genai_attrs(span: Any, result: Any) -> None:
            """Set GenAI semantic convention attributes on span."""
            span.set_attribute("gen_ai.system", agent_name)
            span.set_attribute("gen_ai.request.model", settings.llm_model)

            if isinstance(result, dict):
                usage = result.get("usage") or {}
                if isinstance(usage, dict):
                    prompt_tokens = usage.get("prompt_tokens") or usage.get("input_tokens", 0)
                    completion_tokens = usage.get("completion_tokens") or usage.get("output_tokens", 0)
                    span.set_attribute("gen_ai.usage.input_tokens", prompt_tokens)
                    span.set_attribute("gen_ai.usage.output_tokens", completion_tokens)

                finish_reason = result.get("finish_reason")
                if not finish_reason and "choices" in result:
                    choices = result["choices"]
                    if choices and isinstance(choices, list):
                        finish_reason = choices[0].get("finish_reason", "")
                if finish_reason:
                    span.set_attribute("gen_ai.response.finish_reason", finish_reason)

        if is_async:
            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                start = time.monotonic()
                with tracer.start_as_current_span(span_name) as span:
                    span.set_attribute("agent.name", agent_name)
                    if skill_name:
                        span.set_attribute("agent.skill", skill_name)
                    try:
                        result = await func(*args, **kwargs)
                        _set_genai_attrs(span, result)
                        duration = time.monotonic() - start
                        span.set_attribute("llm.duration_ms", round(duration * 1000, 3))
                        return result
                    except Exception as exc:
                        span.record_exception(exc)
                        if _OTEL_TRACE_AVAILABLE and Status is not None:
                            span.set_status(Status(StatusCode.ERROR, str(exc)))
                        raise

            return async_wrapper  # type: ignore[return-value]

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            start = time.monotonic()
            with tracer.start_as_current_span(span_name) as span:
                span.set_attribute("agent.name", agent_name)
                if skill_name:
                    span.set_attribute("agent.skill", skill_name)
                try:
                    result = func(*args, **kwargs)
                    _set_genai_attrs(span, result)
                    duration = time.monotonic() - start
                    span.set_attribute("llm.duration_ms", round(duration * 1000, 3))
                    return result
                except Exception as exc:
                    span.record_exception(exc)
                    if _OTEL_TRACE_AVAILABLE and Status is not None:
                        span.set_status(Status(StatusCode.ERROR, str(exc)))
                    raise

        return sync_wrapper  # type: ignore[return-value]

    return decorator


# ------------------------------------------------------------------
# trace_rerun
# ------------------------------------------------------------------
def trace_rerun(platform: str) -> Callable[[F], F]:
    """Decorator to trace rerun operations.

    为重跑操作创建 span，记录 platform、instance_id、result 等属性。

    Args:
        platform: Target platform name (e.g., 'k8s', 'ecs').
    """
    def decorator(func: F) -> F:
        tracer = get_tracer("aegisops.tracing")
        is_async = asyncio.iscoroutinefunction(func)

        def _extract_instance_id(args: tuple[Any, ...], kwargs: dict[str, Any]) -> str:
            # 尝试从第一个位置参数或 kwargs 中提取 instance_id
            if args and isinstance(args[0], str):
                return args[0]
            return kwargs.get("instance_id", "unknown")

        if is_async:
            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                instance_id = _extract_instance_id(args, kwargs)
                with tracer.start_as_current_span("rerun.execution") as span:
                    span.set_attribute("platform", platform)
                    span.set_attribute("instance_id", instance_id)
                    try:
                        result = await func(*args, **kwargs)
                        success = bool(result) if not isinstance(result, dict) else result.get("success", False)
                        span.set_attribute("result", "success" if success else "failure")
                        return result
                    except Exception as exc:
                        span.record_exception(exc)
                        span.set_attribute("result", "error")
                        if _OTEL_TRACE_AVAILABLE and Status is not None:
                            span.set_status(Status(StatusCode.ERROR, str(exc)))
                        raise

            return async_wrapper  # type: ignore[return-value]

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            instance_id = _extract_instance_id(args, kwargs)
            with tracer.start_as_current_span("rerun.execution") as span:
                span.set_attribute("platform", platform)
                span.set_attribute("instance_id", instance_id)
                try:
                    result = func(*args, **kwargs)
                    success = bool(result) if not isinstance(result, dict) else result.get("success", False)
                    span.set_attribute("result", "success" if success else "failure")
                    return result
                except Exception as exc:
                    span.record_exception(exc)
                    span.set_attribute("result", "error")
                    if _OTEL_TRACE_AVAILABLE and Status is not None:
                        span.set_status(Status(StatusCode.ERROR, str(exc)))
                    raise

        return sync_wrapper  # type: ignore[return-value]

    return decorator


# ------------------------------------------------------------------
# trace_decision_tree
# ------------------------------------------------------------------
def trace_decision_tree() -> Callable[[F], F]:
    """Decorator to trace decision tree evaluation.

    为决策树评估创建 span，记录 rule_id、confidence、action、result 等属性。
    被装饰函数的返回值应为 dict 或包含相关字段的对象以便自动提取属性。
    """
    def decorator(func: F) -> F:
        tracer = get_tracer("aegisops.tracing")
        is_async = asyncio.iscoroutinefunction(func)

        def _extract_attrs(result: Any) -> dict[str, Any]:
            attrs: dict[str, Any] = {}
            if isinstance(result, dict):
                attrs["rule_id"] = result.get("rule_id", "unknown")
                attrs["confidence"] = result.get("confidence", 0.0)
                attrs["action"] = result.get("action", "unknown")
                attrs["result"] = "success" if result.get("success", False) else "failure"
            else:
                attrs["result"] = "success" if bool(result) else "failure"
            return attrs

        if is_async:
            @functools.wraps(func)
            async def async_wrapper(*args: Any, **kwargs: Any) -> Any:
                with tracer.start_as_current_span("decision.tree.evaluate") as span:
                    try:
                        result = await func(*args, **kwargs)
                        attrs = _extract_attrs(result)
                        for key, value in attrs.items():
                            span.set_attribute(key, value)
                        return result
                    except Exception as exc:
                        span.record_exception(exc)
                        span.set_attribute("result", "error")
                        if _OTEL_TRACE_AVAILABLE and Status is not None:
                            span.set_status(Status(StatusCode.ERROR, str(exc)))
                        raise

            return async_wrapper  # type: ignore[return-value]

        @functools.wraps(func)
        def sync_wrapper(*args: Any, **kwargs: Any) -> Any:
            with tracer.start_as_current_span("decision.tree.evaluate") as span:
                try:
                    result = func(*args, **kwargs)
                    attrs = _extract_attrs(result)
                    for key, value in attrs.items():
                        span.set_attribute(key, value)
                    return result
                except Exception as exc:
                    span.record_exception(exc)
                    span.set_attribute("result", "error")
                    if _OTEL_TRACE_AVAILABLE and Status is not None:
                        span.set_status(Status(StatusCode.ERROR, str(exc)))
                    raise

        return sync_wrapper  # type: ignore[return-value]

    return decorator
