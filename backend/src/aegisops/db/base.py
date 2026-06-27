"""SQLAlchemy declarative base and database utilities."""

from sqlalchemy.ext.asyncio import AsyncAttrs
from sqlalchemy.orm import DeclarativeBase


class Base(AsyncAttrs, DeclarativeBase):
    """Base class for all ORM models.

    Uses AsyncAttrs for async attribute access compatibility.
    """

    pass
