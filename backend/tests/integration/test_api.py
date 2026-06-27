"""Integration tests for REST API endpoints."""

import pytest
from httpx import AsyncClient


class TestHealthEndpoints:
    """Test health and metrics endpoints."""

    @pytest.mark.asyncio
    async def test_health_endpoint(self, async_client: AsyncClient):
        """GET /api/v1/health should return system health status."""
        response = await async_client.get("/api/v1/health")
        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert "checks" in data
        assert "timestamp" in data

    @pytest.mark.asyncio
    async def test_ready_endpoint(self, async_client: AsyncClient):
        """GET /api/v1/ready should return readiness status."""
        response = await async_client.get("/api/v1/ready")
        assert response.status_code in (200, 503)
        data = response.json()
        assert "status" in data

    @pytest.mark.asyncio
    async def test_metrics_endpoint(self, async_client: AsyncClient):
        """GET /api/v1/metrics should return Prometheus metrics."""
        response = await async_client.get("/api/v1/metrics")
        assert response.status_code == 200
        assert "text/plain" in response.headers.get("content-type", "")


class TestAlertEndpoints:
    """Test alert CRUD endpoints."""

    @pytest.mark.asyncio
    async def test_create_alert(self, async_client: AsyncClient):
        """POST /api/v1/alerts should create a new alert."""
        payload = {
            "alert_id": "test-alert-001",
            "source": "dataworks",
            "instance_id": "dw-test-instance-001",
            "project_space": "test_project",
            "severity": "P2",
            "raw_payload": {"error": "test error"},
        }
        response = await async_client.post("/api/v1/alerts", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert data["alert_id"] == payload["alert_id"]
        assert data["status"] == "created"

    @pytest.mark.asyncio
    async def test_list_alerts(self, async_client: AsyncClient):
        """GET /api/v1/alerts should return paginated alerts."""
        response = await async_client.get("/api/v1/alerts")
        assert response.status_code == 200
        data = response.json()
        assert "total" in data
        assert "items" in data
        assert isinstance(data["items"], list)

    @pytest.mark.asyncio
    async def test_get_alert_not_found(self, async_client: AsyncClient):
        """GET /api/v1/alerts/{id} should return 404 for non-existent alert."""
        response = await async_client.get("/api/v1/alerts/non-existent")
        assert response.status_code == 404


class TestRuleEndpoints:
    """Test rule management endpoints."""

    @pytest.mark.asyncio
    async def test_list_rules(self, async_client: AsyncClient):
        """GET /api/v1/rules should return rule list."""
        response = await async_client.get("/api/v1/rules")
        assert response.status_code == 200
        data = response.json()
        assert "total" in data
        assert "items" in data

    @pytest.mark.asyncio
    async def test_create_and_update_rule(self, async_client: AsyncClient):
        """Create and update a rule."""
        payload = {
            "rule_id": "test_rule_001",
            "name": "Test Rule",
            "error_pattern": "test_pattern",
            "rule_yaml": "name: Test Rule\\naction: escalate\\nmin_confidence: 0.7",
            "is_safe_to_rerun": False,
            "min_confidence": 0.7,
        }
        response = await async_client.post("/api/v1/rules", json=payload)
        assert response.status_code == 200
        created = response.json()
        assert created["rule_id"] == "test_rule_001"

        # Update
        update_payload = {"name": "Updated Test Rule", "min_confidence": 0.8}
        response = await async_client.put(f"/api/v1/rules/test_rule_001", json=update_payload)
        assert response.status_code == 200
        updated = response.json()
        assert updated["version"] == 2
