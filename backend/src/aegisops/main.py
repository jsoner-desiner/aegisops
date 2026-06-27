"""AegisOps FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.websockets import WebSocket

from aegisops import __version__, logger
from aegisops.cache.redis import close_redis
from aegisops.config import get_settings
from aegisops.db.session import close_db_connections
from aegisops.gateway import router
from aegisops.gateway.routes_observability import router as obs_router
from aegisops.gateway.websocket import websocket_endpoint
from aegisops.messaging.kafka import close_kafka_client

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan context manager.

    Handles startup and shutdown lifecycle events.
    """
    # Startup
    logger.info(
        "application_startup",
        app_name=settings.app_name,
        version=settings.app_version,
        debug=settings.debug,
    )
    yield
    # Shutdown
    logger.info("application_shutdown")
    await close_db_connections()
    await close_redis()
    await close_kafka_client()


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    description="7x24 Automated Operations Harness Engineering System",
    docs_url="/docs" if settings.debug else None,
    redoc_url="/redoc" if settings.debug else None,
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if settings.debug else [],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include API routes
app.include_router(router)
app.include_router(obs_router)

# WebSocket endpoint
app.add_api_websocket_route("/ws/v1/alerts", websocket_endpoint)


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "aegisops.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
    )
