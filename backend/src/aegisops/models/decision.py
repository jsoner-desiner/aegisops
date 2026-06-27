"""Decision ORM model."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, Numeric, String, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from aegisops.db.base import Base


class Decision(Base):
    """Decision entity representing the action chosen by the decision engine."""

    __tablename__ = "decisions"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    diagnosis_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("diagnoses.id"), nullable=False, index=True
    )
    action: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        comment="rerun, rerun_with_approval, fix_code, investigate, escalate",
    )
    parameters: Mapped[dict | None] = mapped_column(JSON)
    adjusted_confidence: Mapped[float | None] = mapped_column(Numeric(3, 2))
    matched_rule: Mapped[str | None] = mapped_column(String(64), index=True)
    rule_level: Mapped[int | None] = mapped_column(
        comment="1=exact, 2=category, 3=default"
    )
    executed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    executed_by: Mapped[str | None] = mapped_column(
        String(64), comment="agent / user:username"
    )
    result: Mapped[str | None] = mapped_column(
        String(16), comment="success, failed, cancelled, pending"
    )
    result_detail: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    # Relationships
    diagnosis: Mapped["Diagnosis"] = relationship("Diagnosis", back_populates="decisions")
