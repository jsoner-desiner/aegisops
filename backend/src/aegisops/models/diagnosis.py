"""Diagnosis ORM model."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, Numeric, String, Text, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from aegisops.db.base import Base


class Diagnosis(Base):
    """Diagnosis entity representing the AI diagnosis result for an alert."""

    __tablename__ = "diagnoses"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    alert_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("alerts.id"), nullable=False, index=True
    )
    error_pattern: Mapped[str | None] = mapped_column(
        String(64), index=True, comment="Error pattern identifier"
    )
    error_category: Mapped[str | None] = mapped_column(
        String(64), index=True, comment="Error category"
    )
    confidence: Mapped[float | None] = mapped_column(
        Numeric(3, 2), comment="LLM confidence 0.00~1.00"
    )
    severity: Mapped[str | None] = mapped_column(String(16))
    root_cause_summary: Mapped[str | None] = mapped_column(Text)
    evidence: Mapped[list | None] = mapped_column(JSON, comment="Supporting evidence list")
    context: Mapped[dict | None] = mapped_column(
        JSON, comment="Environment context: code changes, upstream status, etc."
    )
    report_markdown: Mapped[str | None] = mapped_column(
        Text, comment="Human-readable diagnosis report"
    )
    conclusion_json: Mapped[dict | None] = mapped_column(
        JSON, comment="Machine-readable diagnosis conclusion"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    alert: Mapped[Alert] = relationship("Alert", back_populates="diagnosis")
    decisions: Mapped[list[Decision]] = relationship(
        "Decision", back_populates="diagnosis"
    )
