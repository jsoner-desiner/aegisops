"""Alert ORM model."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from aegisops.db.base import Base


class Alert(Base):
    """Alert entity representing a failure or anomaly detected by monitoring."""

    __tablename__ = "alerts"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    alert_id: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    source: Mapped[str] = mapped_column(
        String(32), nullable=False, index=True, comment="dataworks, airflow, prometheus..."
    )
    instance_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    project_space: Mapped[str | None] = mapped_column(String(64), index=True)
    severity: Mapped[str] = mapped_column(
        String(16), nullable=False, default="P2", comment="P0, P1, P2, P3"
    )
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="open",
        index=True,
        comment="open, diagnosing, resolved, escalated",
    )
    raw_payload: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Relationships
    diagnosis: Mapped[Diagnosis | None] = relationship(
        "Diagnosis", back_populates="alert", uselist=False
    )
