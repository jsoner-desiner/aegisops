"""Platform adapter factory and registry."""

from typing import Any

from aegisops.adapter.base import PlatformAdapter
from aegisops.adapter.dataworks import DataWorksAdapter

# Registry of available adapters
_ADAPTER_REGISTRY: dict[str, type[PlatformAdapter]] = {
    "dataworks": DataWorksAdapter,
    # Future adapters:
    # "airflow": AirflowAdapter,
    # "dolphinscheduler": DolphinSchedulerAdapter,
    # "prometheus": PrometheusAdapter,
}


def get_adapter(name: str, config: dict[str, Any]) -> PlatformAdapter:
    """Factory function to create a platform adapter by name.

    Args:
        name: Adapter type name (e.g., 'dataworks', 'airflow')
        config: Adapter-specific configuration dict

    Returns:
        Configured PlatformAdapter instance

    Raises:
        ValueError: If adapter type is not registered
    """
    adapter_cls = _ADAPTER_REGISTRY.get(name)
    if adapter_cls is None:
        available = ", ".join(_ADAPTER_REGISTRY.keys())
        raise ValueError(
            f"Unknown adapter type: '{name}'. "
            f"Available adapters: {available}"
        )
    return adapter_cls(name, config)


def list_adapters() -> list[str]:
    """Return list of registered adapter names."""
    return list(_ADAPTER_REGISTRY.keys())


def register_adapter(name: str, adapter_cls: type[PlatformAdapter]) -> None:
    """Register a custom adapter at runtime."""
    _ADAPTER_REGISTRY[name] = adapter_cls


__all__ = [
    "PlatformAdapter",
    "DataWorksAdapter",
    "get_adapter",
    "list_adapters",
    "register_adapter",
]
