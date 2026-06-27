"""Kafka async producer/consumer wrapper.

Used for event-driven communication between modules.
"""

import asyncio
import json
from typing import Any, Callable

from kafka import KafkaProducer, KafkaConsumer
from kafka.errors import KafkaError

from aegisops.config import get_settings
from aegisops import logger

_settings = get_settings()

# Topic definitions
TOPICS = {
    "ALERTS_RAW": "alerts.raw",
    "ALERTS_PROCESSED": "alerts.processed",
    "DIAGNOSIS_REQUEST": "diagnosis.request",
    "DIAGNOSIS_COMPLETED": "diagnosis.completed",
    "DECISION_MADE": "decision.made",
    "ACTION_EXECUTED": "action.executed",
    "RULE_EVOLUTION": "rule.evolution",
    "AUDIT_EVENT": "audit.event",
}


class KafkaClient:
    """Kafka client for producing and consuming events."""

    def __init__(self, bootstrap_servers: str | None = None) -> None:
        self.bootstrap_servers = bootstrap_servers or _settings.kafka_bootstrap_servers
        self._producer: KafkaProducer | None = None

    def _get_producer(self) -> KafkaProducer:
        """Lazy initialization of Kafka producer."""
        if self._producer is None:
            self._producer = KafkaProducer(
                bootstrap_servers=self.bootstrap_servers,
                value_serializer=lambda v: json.dumps(v, ensure_ascii=False).encode("utf-8"),
                key_serializer=lambda k: k.encode("utf-8") if k else None,
                retries=3,
                acks="all",
            )
        return self._producer

    async def send(
        self,
        topic: str,
        value: dict[str, Any],
        key: str | None = None,
    ) -> None:
        """Send a message to a Kafka topic asynchronously."""
        try:
            producer = self._get_producer()
            future = producer.send(topic, value=value, key=key)
            # Run blocking send in executor
            loop = asyncio.get_event_loop()
            record_metadata = await loop.run_in_executor(None, future.get, 10)
            logger.info(
                "kafka_message_sent",
                topic=topic,
                partition=record_metadata.partition,
                offset=record_metadata.offset,
            )
        except KafkaError as e:
            logger.error("kafka_send_failed", topic=topic, error=str(e))
            raise

    async def close(self) -> None:
        """Close producer connection."""
        if self._producer is not None:
            self._producer.close()
            self._producer = None

    def create_consumer(
        self,
        topic: str,
        group_id: str,
        auto_offset_reset: str = "latest",
    ) -> KafkaConsumer:
        """Create a Kafka consumer for a topic.

        Note: Consumer should be run in a background thread/task.
        """
        return KafkaConsumer(
            topic,
            bootstrap_servers=self.bootstrap_servers,
            group_id=group_id,
            auto_offset_reset=auto_offset_reset,
            value_deserializer=lambda m: json.loads(m.decode("utf-8")),
            key_deserializer=lambda m: m.decode("utf-8") if m else None,
        )


# Global client instance
_kafka_client: KafkaClient | None = None


async def get_kafka_client() -> KafkaClient:
    """Get or create global Kafka client."""
    global _kafka_client
    if _kafka_client is None:
        _kafka_client = KafkaClient()
    return _kafka_client


async def close_kafka_client() -> None:
    """Close global Kafka client."""
    global _kafka_client
    if _kafka_client is not None:
        await _kafka_client.close()
        _kafka_client = None
