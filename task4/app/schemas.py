"""Shapes of the JSON the API receives and returns (Pydantic models)."""

from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.models import EventStatus

# Limited to characters that are safe to use in the GET /events/{id} URL.
EventId = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        max_length=100,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]*$",
    ),
]
EventType = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]


class HealthResponse(BaseModel):
    """Response body of GET /health."""

    status: str


class EventCreate(BaseModel):
    """Request body of POST /events: what the sender may set."""

    id: EventId
    type: EventType
    payload: dict[str, Any]


class EventRead(BaseModel):
    """An event as the API returns it."""

    # Lets FastAPI build this from a database object, not only from a dict.
    model_config = ConfigDict(from_attributes=True)

    id: str
    type: str
    payload: dict[str, Any]
    status: EventStatus
    attempts: int
    last_error: str | None
    next_attempt_at: datetime | None
    created_at: datetime


class EventAccepted(EventRead):
    """Response of POST /events."""

    duplicate: bool = False  # True if this id had already been stored


class SummaryResponse(BaseModel):
    """Response of GET /events/failed/summary."""

    summary: str


class StatsResponse(BaseModel):
    """Response of GET /stats: number of events in each status."""

    pending: int
    delivered: int
    failed: int
