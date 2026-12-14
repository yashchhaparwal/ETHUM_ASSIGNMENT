"""The FastAPI application."""

from contextlib import asynccontextmanager

import httpx2
from fastapi import Depends, FastAPI, HTTPException, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import Base, SessionLocal, engine, get_db
from app.delivery import REQUEST_TIMEOUT_SECONDS, DeliveryWorker
from app.models import Event, EventStatus  # importing also registers the table
from app.schemas import (
    EventAccepted,
    EventCreate,
    EventRead,
    HealthResponse,
    StatsResponse,
    SummaryResponse,
)
from app.summary import SummaryError, latest_failures, summarize


def build_worker() -> DeliveryWorker:
    """Create the real worker. Tests replace this function."""
    client = httpx2.Client(timeout=REQUEST_TIMEOUT_SECONDS)
    return DeliveryWorker(SessionLocal, client)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Code before "yield" runs at server startup, code after it at shutdown."""
    # Creates missing tables. It does NOT change tables that already exist.
    Base.metadata.create_all(bind=engine)
    worker = build_worker()
    worker.start()  # picks up any events left pending by an earlier run
    try:
        yield
    finally:
        worker.stop()


app = FastAPI(title="Webhook Ingestion Service", lifespan=lifespan)


@app.get("/health", response_model=HealthResponse)
def health():
    """Tell the caller that the service is running."""
    return {"status": "ok"}


@app.post("/events", response_model=EventAccepted, status_code=201)
def create_event(data: EventCreate, response: Response, db: Session = Depends(get_db)):
    """Save a received event: 201 if it is new, 200 if it is a duplicate."""
    event = Event(id=data.id, type=data.type, payload=data.payload)
    db.add(event)
    duplicate = False
    try:
        # Insert first and handle the refusal. Checking "does it exist?" first
        # would let two simultaneous requests both answer "no".
        db.commit()
    except IntegrityError:
        db.rollback()
        event = db.get(Event, data.id)
        if event is None:  # the insert failed for some other reason
            raise
        duplicate = True
        response.status_code = 200  # not an error, so senders stop resending

    result = EventAccepted.model_validate(event)
    result.duplicate = duplicate
    return result


@app.get("/stats", response_model=StatsResponse)
def stats(db: Session = Depends(get_db)):
    """Count the events in each status."""
    counts = {status.value: 0 for status in EventStatus}  # include the zeros
    query = select(Event.status, func.count()).group_by(Event.status)
    for status, count in db.execute(query):
        counts[status.value] = count
    return counts


@app.get("/events/failed/summary", response_model=SummaryResponse)
def failed_summary(db: Session = Depends(get_db)):
    """Summarise the latest failed events in plain English."""
    failures = latest_failures(db)
    db.close()  # do not hold the database while waiting for Gemini
    if not failures:
        return {"summary": "No events have failed."}  # nothing to ask Gemini
    try:
        return {"summary": summarize(failures)}
    except SummaryError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc))


@app.get("/events/{event_id}", response_model=EventRead)
def read_event(event_id: str, db: Session = Depends(get_db)):
    """Return one event, or 404 if there is no such id."""
    event = db.get(Event, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return event
