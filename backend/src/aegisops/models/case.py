"""Case library ORM model."""

from datetime import datetime

from sqlalchemy import JSON, BigInteger, DateTime, String, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from aegisops.db.base import Base


class CaseLibrary(Base):
    """Case library entity for historical fault handling records.

    Each case records the complete resolution path of a fault,
    used for confidence adjustment and rule evolution.
    """

    __tablename__ = "case_library"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    error_pattern: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    error_category: Mapped[str | None] = mapped_column(String(64), index=True)
    diagnosis_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("diagnoses.id")
    )
    decision_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("decisions.id")
    )
    resolution: Mapped[dict | None] = mapped_column(
        JSON,
        comment="Resolution path: retry_count, trigger_type, code_deployed",
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
