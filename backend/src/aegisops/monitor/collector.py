"""Alert collector for polling failed instances from platform adapters.

The collector runs periodically to detect failures and emit standardized
alert events to the message bus.
"""

from datetime import datetime, timedelta
from typing import Any

from aegisops.adapter import get_adapter, PlatformAdapter
from aegisops.adapter.base import InstanceInfo
from aegisops.config import get_settings
from aegisops.messaging.kafka import get_kafka_client, TOPICS
from aegisops.cache.redis import cache_set, cache_get

_settings = get_settings()


class AlertCollector:
    """Collects failed instances from platform adapters and emits alert events.

    Supports multiple adapters simultaneously (e.g., DataWorks + Airflow).
    """

    def __init__(self) -> None:
        self._adapters: dict[str, PlatformAdapter] = {}
        self._load_adapters()

    def _load_adapters(self) -> None:
        """Load configured platform adapters."""
        # In production, load from configuration file or database
        # TODO: Load adapter configs from a dedicated config source
        adapter_configs: dict[str, dict[str, Any]] = {
            "dataworks": {
                "endpoint": "",
                "access_key_id": "",
                "access_key_secret": "",
                "region_id": "cn-hangzhou",
            },
        }
        for name, config in adapter_configs.items():
            try:
                self._adapters[name] = get_adapter(name, config)
            except ValueError:
                continue  # Adapter not available

    async def collect(self, project_space: str | None = None) -> list[dict[str, Any]]:
        """Collect failed instances from all adapters and emit alert events.

        Args:
            project_space: Optional project space filter

        Returns:
            List of emitted alert events
        """
        alerts = []
        end_time = datetime.utcnow()
        start_time = end_time - timedelta(hours=1)

        for adapter_name, adapter in self._adapters.items():
            try:
                instances = await adapter.list_failed_instances(
                    project_space=project_space,
                    start_time=start_time.isoformat(),
                    end_time=end_time.isoformat(),
                    limit=100,
                )

                for instance in instances:
                    alert = self._format_alert(adapter_name, instance)
                    alerts.append(alert)

                    # Emit to Kafka
                    kafka = await get_kafka_client()
                    await kafka.send(
                        TOPICS["ALERTS_RAW"],
                        value=alert,
                        key=alert["alert_id"],
                    )

            except Exception as e:
                # Log error but continue with other adapters
                continue

        return alerts

    def _format_alert(
        self,
        adapter_name: str,
        instance: InstanceInfo,
    ) -> dict[str, Any]:
        """Format instance info into standardized alert event."""
        alert_id = f"{adapter_name}-{instance.instance_id}-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}"

        return {
            "alert_id": alert_id,
            "source": adapter_name,
            "instance_id": instance.instance_id,
            "project_space": instance.project_space,
            "node_name": instance.node_name,
            "owner": instance.owner,
            "severity": self._infer_severity(instance),
            "status": "open",
            "detected_at": datetime.utcnow().isoformat(),
            "raw_payload": instance.raw_data,
        }

    def _infer_severity(self, instance: InstanceInfo) -> str:
        """Infer alert severity from instance metadata."""
        # Priority-based severity mapping
        if instance.priority <= 1:
            return "P0"
        elif instance.priority <= 3:
            return "P1"
        elif instance.priority <= 5:
            return "P2"
        return "P3"

    async def close(self) -> None:
        """Close all adapter connections."""
        for adapter in self._adapters.values():
            if hasattr(adapter, "close"):
                await adapter.close()
