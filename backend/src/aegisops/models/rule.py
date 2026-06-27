"""Rule ORM model."""

from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from aegisops.db.base import Base


class Rule(Base):
    """Rule entity representing a decision rule in the rule engine.

    Each rule is stored as YAML and parsed at runtime.
    """

    __tablename__ = "rules"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    rule_id: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    error_pattern: Mapped[str | None] = mapped_column(String(64), index=True)
    error_category: Mapped[str | None] = mapped_column(String(64), index=True)
    rule_yaml: Mapped[str] = mapped_column(Text, nullable=False)
    version: Mapped[int] = mapped_column(default=1)
    is_safe_to_rerun: Mapped[bool] = mapped_column(default=False)
    min_confidence: Mapped[float] = mapped_column(
        Numeric(3, 2), default=0.70
    )
    status: Mapped[str] = mapped_column(
        String(16),
        default="active",
        comment="active, deprecated, draft",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
    )
