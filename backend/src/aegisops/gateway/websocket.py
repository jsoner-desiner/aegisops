"""WebSocket handler for real-time alert streaming.

Provides bidirectional communication between clients and the AegisOps server
for real-time alert notifications and status updates.
"""

import json
from typing import Any

from fastapi import WebSocket, WebSocketDisconnect


class ConnectionManager:
    """Manages WebSocket connections for real-time communication."""

    def __init__(self) -> None:
        self._active_connections: list[WebSocket] = []

    async def connect(self, websocket: WebSocket) -> None:
        """Accept a new WebSocket connection."""
        await websocket.accept()
        self._active_connections.append(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        """Remove a WebSocket connection."""
        if websocket in self._active_connections:
            self._active_connections.remove(websocket)

    async def broadcast(self, message: dict[str, Any]) -> None:
        """Broadcast a message to all connected clients."""
        disconnected = []
        for connection in self._active_connections:
            try:
                await connection.send_json(message)
            except Exception:
                disconnected.append(connection)

        # Clean up dead connections
        for conn in disconnected:
            self.disconnect(conn)

    async def send_to_client(
        self,
        websocket: WebSocket,
        message: dict[str, Any],
    ) -> None:
        """Send a message to a specific client."""
        await websocket.send_json(message)


# Global connection manager instance
manager = ConnectionManager()


async def websocket_endpoint(websocket: WebSocket) -> None:
    """WebSocket endpoint for real-time alert streaming.

    Clients connect to /ws/v1/alerts to receive real-time updates.
    """
    await manager.connect(websocket)
    try:
        while True:
            # Receive messages from client (e.g., subscription filters)
            data = await websocket.receive_text()
            try:
                message = json.loads(data)
                # Handle client messages (e.g., filter subscriptions)
                if message.get("action") == "ping":
                    await manager.send_to_client(
                        websocket,
                        {"type": "pong", "timestamp": message.get("timestamp")},
                    )
            except json.JSONDecodeError:
                await manager.send_to_client(
                    websocket,
                    {"type": "error", "message": "Invalid JSON"},
                )
    except WebSocketDisconnect:
        manager.disconnect(websocket)
    except Exception:
        manager.disconnect(websocket)


async def broadcast_alert(alert_data: dict[str, Any]) -> None:
    """Broadcast a new alert to all connected WebSocket clients."""
    await manager.broadcast(
        {
            "type": "alert",
            "data": alert_data,
            "timestamp": alert_data.get("detected_at"),
        }
    )


async def broadcast_diagnosis_update(
    alert_id: str,
    diagnosis_status: str,
) -> None:
    """Broadcast diagnosis status update."""
    await manager.broadcast(
        {
            "type": "diagnosis_update",
            "alert_id": alert_id,
            "status": diagnosis_status,
        }
    )
