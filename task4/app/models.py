"""Database tables, written as Python classes."""

import enum
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, Enum, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


def utc_now() -> datetime:
    """Current time in UTC.

    SQLite does not store time zones, so we remove the zone before saving.
    Every datetime in this database is UTC.
    """
    return datetime.now(timezone.utc).replace(tzinfo=None)


class EventStatus(str, enum.Enum):
    """The only values the status column may hold."""

    pending = "pending"
    delivered = "delivered"
    failed = "failed"


class Event(Base):
    """One received webhook event (one row in the "events" table)."""

    __tablename__ = "events"

    # Chosen by the sender. Being the primary key, the database itself refuses
    # a second row with the same id, even for simultaneous requests.
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    type: Mapped[str] = mapped_column(String(100))
    payload: Mapped[dict] = mapped_column(JSON)
    status: Mapped[EventStatus] = mapped_column(
        # create_constraint makes the database itself reject other values.
        Enum(EventStatus, create_constraint=True),
        default=EventStatus.pending,
    )
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    last_error: Mapped[str | None] = mapped_column(Text)
    next_attempt_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now)
