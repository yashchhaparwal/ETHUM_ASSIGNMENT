"""The FastAPI application."""

from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from app.database import Base, engine, get_db
from app.models import Event  # importing also registers the table on Base
from app.schemas import EventCreate, EventRead, HealthResponse


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Code before "yield" runs once, when the server starts."""
    # Creates missing tables. It does NOT change tables that already exist.
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="Webhook Ingestion Service", lifespan=lifespan)


@app.get("/health", response_model=HealthResponse)
def health():
    """Tell the caller that the service is running."""
    return {"status": "ok"}


@app.post("/events", response_model=EventRead, status_code=201)
def create_event(data: EventCreate, db: Session = Depends(get_db)):
    """Save a received event. It starts as "pending"."""
    event = Event(type=data.type, payload=data.payload)
    db.add(event)
    db.commit()
    db.refresh(event)  # reload to get id, created_at and the other defaults
    return event


@app.get("/events/{event_id}", response_model=EventRead)
def read_event(event_id: int, db: Session = Depends(get_db)):
    """Return one event, or 404 if there is no such id."""
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return event
