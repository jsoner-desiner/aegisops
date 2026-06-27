"""DataWorks platform adapter.

Implements the PlatformAdapter interface for Alibaba Cloud DataWorks.
This is a reference implementation; actual API calls should be replaced
with real DataWorks OpenAPI invocations.
"""

import asyncio
from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential

from aegisops.adapter.base import InstanceInfo, LogEntry, PlatformAdapter


class DataWorksAdapter(PlatformAdapter):
    """Adapter for Alibaba Cloud DataWorks platform.

    Configuration expected:
        - endpoint: DataWorks OpenAPI endpoint
        - access_key_id: Alibaba Cloud Access Key
        - access_key_secret: Alibaba Cloud Secret Key
        - region_id: e.g., cn-hangzhou
    """

    def __init__(self, name: str, config: dict[str, Any]) -> None:
        super().__init__(name, config)
        self.endpoint = config.get("endpoint", "https://dataworks.aliyuncs.com")
        self.access_key_id = config.get("access_key_id", "")
        self.access_key_secret = config.get("access_key_secret", "")
        self.region_id = config.get("region_id", "cn-hangzhou")
        self._client: httpx.AsyncClient | None = None

    @property
    def client(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                base_url=self.endpoint,
                timeout=httpx.Timeout(30.0, connect=10.0),
            )
        return self._client

    async def health_check(self) -> dict[str, Any]:
        """Check DataWorks API availability."""
        try:
            # In production, call a lightweight API like GetProject
            response = await self.client.get("/health")
            return {"status": "healthy", "platform": "dataworks"}
        except Exception as e:
            return {"status": "unhealthy", "error": str(e)}

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10))
    async def list_failed_instances(
        self,
        project_space: str | None = None,
        start_time: str | None = None,
        end_time: str | None = None,
        limit: int = 100,
    ) -> list[InstanceInfo]:
        """List failed instances from DataWorks.

        In production, this calls the ListInstances API with status=FAILED.
        """
        # Placeholder: simulate API call
        # Real implementation:
        # response = await self.client.post(
        #     "/",
        #     json={
        #         "Action": "ListInstances",
        #         "Status": "FAILED",
        #         "ProjectEnv": "PROD",
        #         "PageSize": limit,
        #     },
        # )
        # data = response.json()
        # return [self._parse_instance(item) for item in data["Instances"]]

        # Simulated response for development
        return [
            InstanceInfo(
                instance_id=f"dw-{project_space or 'default'}-instance-{i:04d}",
                project_space=project_space or "default_project",
                node_name=f"node_{i}",
                owner="ops_team",
                priority=1,
                status="FAILED",
                raw_data={"source": "dataworks", "biz_date": "2026-06-25"},
            )
            for i in range(min(limit, 5))
        ]

    async def get_instance_detail(self, instance_id: str) -> InstanceInfo:
        """Get instance detail from DataWorks."""
        # Real implementation: call GetInstance API
        return InstanceInfo(
            instance_id=instance_id,
            project_space="default_project",
            node_name=f"node_{instance_id}",
            owner="ops_team",
            priority=1,
            status="FAILED",
            raw_data={"detail": "placeholder"},
        )

    async def get_instance_logs(
        self,
        instance_id: str,
        log_type: str | None = None,
    ) -> list[LogEntry]:
        """Retrieve instance logs.

        DataWorks typically provides:
        - SQL logs (node execution SQL)
        - Cupid logs (MaxCompute engine logs)
        - Mixed logs (scheduler + engine combined)
        """
        # Real implementation: call GetNodeLog API
        logs = []
        if log_type is None or log_type == "sql":
            logs.append(
                LogEntry(
                    log_type="sql",
                    content=f"-- SQL execution log for {instance_id}\nSELECT * FROM dim_user WHERE dt='20260625';",
                )
            )
        if log_type is None or log_type == "cupid":
            logs.append(
                LogEntry(
                    log_type="cupid",
                    content=f"ODPS-0730012: CupidError... kube master stop\nInstance: {instance_id}",
                    level="ERROR",
                )
            )
        return logs

    async def get_upstream_dependencies(self, instance_id: str) -> list[InstanceInfo]:
        """Get upstream dependencies."""
        # Real implementation: call GetInstanceUpstreamAndDownstream API
        return []

    async def rerun_instance(
        self,
        instance_id: str,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Trigger instance rerun via DataWorks API."""
        # Real implementation: call RerunInstance API
        return {"instance_id": instance_id, "status": "rerun_triggered", "rerun_id": f"rr-{instance_id}"}

    async def get_instance_status(self, instance_id: str) -> str:
        """Get current instance status."""
        # Real implementation: call GetInstance API
        return "FAILED"

    async def poll_instance_completion(
        self,
        instance_id: str,
        timeout_seconds: int = 600,
        interval_seconds: int = 10,
    ) -> dict[str, Any]:
        """Poll until instance reaches terminal state."""
        start_time = asyncio.get_event_loop().time()
        while True:
            status = await self.get_instance_status(instance_id)
            if status in ("SUCCESS", "FAILED", "CANCELLED"):
                return {"instance_id": instance_id, "status": status}

            elapsed = asyncio.get_event_loop().time() - start_time
            if elapsed >= timeout_seconds:
                return {
                    "instance_id": instance_id,
                    "status": "TIMEOUT",
                    "message": f"Polling timed out after {timeout_seconds}s",
                }

            await asyncio.sleep(interval_seconds)

    async def close(self) -> None:
        if self._client and not self._client.is_closed:
            await self._client.aclose()
