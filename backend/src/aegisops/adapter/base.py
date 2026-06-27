"""Platform adapter abstract base class.

The adapter layer provides a unified interface for interacting with
various scheduling platforms (DataWorks, Airflow, DolphinScheduler, etc.).
"""

from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel


class InstanceInfo(BaseModel):
    """Normalized instance information across all platforms."""

    instance_id: str
    project_space: str | None = None
    node_name: str | None = None
    owner: str | None = None
    priority: int = 0
    status: str
    start_time: str | None = None
    end_time: str | None = None
    duration_seconds: int | None = None
    raw_data: dict[str, Any] | None = None


class LogEntry(BaseModel):
    """Normalized log entry."""

    log_type: str  # sql, cupid, mixed, stdout, stderr
    content: str
    timestamp: str | None = None
    level: str = "INFO"


class PlatformAdapter(ABC):
    """Abstract base class for platform adapters.

    All platform-specific implementations must inherit from this class
    and implement the abstract methods.
    """

    def __init__(self, name: str, config: dict[str, Any]) -> None:
        self.name = name
        self.config = config

    @abstractmethod
    async def health_check(self) -> dict[str, Any]:
        """Check platform connectivity and health."""
        ...

    @abstractmethod
    async def list_failed_instances(
        self,
        project_space: str | None = None,
        start_time: str | None = None,
        end_time: str | None = None,
        limit: int = 100,
    ) -> list[InstanceInfo]:
        """List failed instances within the given time range."""
        ...

    @abstractmethod
    async def get_instance_detail(self, instance_id: str) -> InstanceInfo:
        """Get detailed information for a specific instance."""
        ...

    @abstractmethod
    async def get_instance_logs(
        self,
        instance_id: str,
        log_type: str | None = None,
    ) -> list[LogEntry]:
        """Retrieve logs for a specific instance."""
        ...

    @abstractmethod
    async def get_upstream_dependencies(self, instance_id: str) -> list[InstanceInfo]:
        """Get upstream dependency instances."""
        ...

    @abstractmethod
    async def rerun_instance(
        self,
        instance_id: str,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Trigger a rerun for the given instance."""
        ...

    @abstractmethod
    async def get_instance_status(self, instance_id: str) -> str:
        """Get current status of an instance."""
        ...

    @abstractmethod
    async def poll_instance_completion(
        self,
        instance_id: str,
        timeout_seconds: int = 600,
        interval_seconds: int = 10,
    ) -> dict[str, Any]:
        """Poll until instance reaches terminal state.

        Returns the final status and any result data.
        """
        ...
