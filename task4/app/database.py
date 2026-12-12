"""Database connection and session setup."""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

# A file called webhooks.db in the folder you start the app from.
DATABASE_URL = "sqlite:///./webhooks.db"

# The engine manages the actual connections to the database.
# SQLite normally refuses to share a connection between threads, but FastAPI
# may use several threads for one request, so we turn that check off.
engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})

# Calling SessionLocal() gives a new session: a "workspace" for reading and
# writing rows. Nothing is saved until you call session.commit().
SessionLocal = sessionmaker(bind=engine, autoflush=False)


class Base(DeclarativeBase):
    """Parent class for all database models."""


def get_db():
    """Give one request its own session, and always close it afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
