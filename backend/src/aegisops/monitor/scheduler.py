"""Monitor scheduler for periodic polling.

Uses APScheduler (via croniter) for cron-based scheduling.
"""

import asyncio
from typing import Any

from croniter import croniter

from aegisops.monitor.collector import AlertCollector


class MonitorScheduler:
    """Schedules periodic monitoring tasks.

    Supports cron expressions for flexible scheduling.
    Default: every 5 minutes.
    """

    def __init__(
        self,
        cron_expression: str = "*/5 * * * *",
        project_spaces: list[str] | None = None,
    ) -> None:
        self.cron = croniter(cron_expression)
        self.project_spaces = project_spaces or ["default_project"]
        self._collector = AlertCollector()
        self._running = False
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        """Start the scheduler loop."""
        self._running = True
        self._task = asyncio.create_task(self._run_loop())

    async def stop(self) -> None:
        """Stop the scheduler loop."""
        self._running = False
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        await self._collector.close()

    async def _run_loop(self) -> None:
        """Main scheduler loop."""
        while self._running:
            # Calculate next run time
            next_run = self.cron.get_next(float)
            now = asyncio.get_event_loop().time()
            wait_seconds = max(0, next_run - now)

            try:
                await asyncio.sleep(wait_seconds)
            except asyncio.CancelledError:
                break

            if not self._running:
                break

            # Execute collection for each project space
            for project_space in self.project_spaces:
                try:
                    await self._collector.collect(project_space=project_space)
                except Exception:
                    # Log and continue; don't let one failure stop the scheduler
                    continue

    async def run_once(self, project_space: str | None = None) -> list[dict[str, Any]]:
        """Run collection once (for testing or manual trigger).

        Args:
            project_space: Specific project space to poll

        Returns:
            List of collected alerts
        """
        return await self._collector.collect(project_space=project_space)
