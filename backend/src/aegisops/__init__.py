"""AegisOps - 7x24 Automated Operations Harness Engineering System."""

import structlog

__version__ = "0.1.0"

# Configure structlog
default_config = {
    "processors": [
        structlog.stdlib.filter_by_level,
        structlog.stdlib.add_logger_name,
        structlog.stdlib.add_log_level,
        structlog.stdlib.PositionalArgumentsFormatter(),
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
        structlog.processors.UnicodeDecoder(),
        structlog.processors.JSONRenderer(),
    ],
    "context_class": dict,
    "logger_factory": structlog.stdlib.LoggerFactory(),
    "wrapper_class": structlog.stdlib.BoundLogger,
    "cache_logger_on_first_use": True,
}

structlog.configure(**default_config)

logger = structlog.get_logger("aegisops")

__all__ = ["__version__", "logger"]
