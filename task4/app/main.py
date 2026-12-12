"""The FastAPI application."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import models  # noqa: F401  (importing registers the tables on Base)
from app.database import Base, engine
from app.schemas import HealthResponse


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
