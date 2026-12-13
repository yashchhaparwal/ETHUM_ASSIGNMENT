"""Shapes of the JSON the API receives and returns (Pydantic models)."""

from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, StringConstraints

from app.models import EventStatus

EventType = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)
]


class HealthResponse(BaseModel):
    """Response body of GET /health."""

    status: str


class EventCreate(BaseModel):
    """Request body of POST /events: what the sender may set."""

    type: EventType
    payload: dict[str, Any]


class EventRead(BaseModel):
    """An event as the API returns it."""

    # Lets FastAPI build this from a database object, not only from a dict.
    model_config = ConfigDict(from_attributes=True)

    id: int
    type: str
    payload: dict[str, Any]
    status: EventStatus
    attempts: int
    last_error: str | None
    next_attempt_at: datetime | None
    created_at: datetime
