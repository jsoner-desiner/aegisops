"""pytest configuration and fixtures."""

import asyncio
from typing import AsyncGenerator, Generator

import pytest
import pytest_asyncio
from fastapi.testclient import TestClient
from httpx import ASGITransport, AsyncClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from aegisops.main import app
from aegisops.db.base import Base
from aegisops.db.session import async_engine

# Sync engine for test cleanup (hardcoded to avoid URL encoding issues)
_sync_engine = create_engine(
    "postgresql://aegisops:aegisops@localhost:5432/aegisops"
)
SyncSession = sessionmaker(bind=_sync_engine)


@pytest_asyncio.fixture(scope="session", autouse=True)
async def setup_database():
    """Create all tables once per session; drop after session."""
    def _create(sync_conn):
        Base.metadata.create_all(bind=sync_conn)

    async with async_engine.connect() as conn:
        await conn.run_sync(_create)
        await conn.commit()

    yield

    def _drop(sync_conn):
        Base.metadata.drop_all(bind=sync_conn)

    async with async_engine.connect() as conn:
        await conn.run_sync(_drop)
        await conn.commit()

    await async_engine.dispose()


@pytest.fixture(autouse=True)
def clean_db():
    """Clean all data before each test (sync, no event loop issues)."""
    with _sync_engine.begin() as conn:
        for table in reversed(list(Base.metadata.sorted_tables)):
            conn.execute(table.delete())
    yield

@pytest_asyncio.fixture(autouse=True)
async def reset_async_engine():
    """Dispose async engine pool before each test to avoid event-loop mismatch."""
    await async_engine.dispose()
    yield


@pytest_asyncio.fixture
async def async_client() -> AsyncGenerator[AsyncClient, None]:
    """Async HTTP client for integration tests."""
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        yield client


@pytest.fixture
def test_client() -> TestClient:
    """Synchronous test client."""
    return TestClient(app)


@pytest.fixture
def sample_rules() -> list[dict]:
    """Sample rules for rule engine testing."""
    return [
        {
            "rule_id": "cupid_resource",
            "name": "Cupid Resource Insufficient",
            "error_pattern": "cupid_resource_insufficient",
            "error_category": "infrastructure",
            "action": "rerun",
            "min_confidence": 0.7,
            "is_safe_to_rerun": True,
        },
        {
            "rule_id": "sql_syntax",
            "name": "SQL Syntax Error",
            "error_pattern": "sql_syntax_error",
            "error_category": "sql",
            "action": "escalate",
            "min_confidence": 0.8,
            "is_safe_to_rerun": False,
        },
        {
            "rule_id": "infrastructure_default",
            "name": "Infrastructure Default",
            "error_category": "infrastructure",
            "action": "rerun_with_approval",
            "min_confidence": 0.5,
            "is_safe_to_rerun": True,
        },
        {
            "rule_id": "_default",
            "name": "Global Default",
            "action": "escalate",
            "min_confidence": 0.0,
            "is_safe_to_rerun": False,
        },
    ]


@pytest.fixture
def sample_diagnosis_context() -> dict:
    """Sample diagnosis context for decision engine testing."""
    return {
        "diagnosis_id": 1,
        "error_pattern": "cupid_resource_insufficient",
        "error_category": "infrastructure",
        "confidence": 0.85,
        "evidence": [
            {"confidence": 0.9, "source": "log_analysis"},
            {"confidence": 0.8, "source": "metric_check"},
        ],
        "context": {
            "code_changes": False,
            "metrics": {"anomalies": ["cpu_spike"]},
        },
        "severity": "P2",
    }
