import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import Event, EventStatus


@pytest.fixture
def client():
    """A test client with its own empty, in-memory database."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,  # one shared connection, so the tables stay
    )
    Base.metadata.create_all(engine)
    TestSession = sessionmaker(bind=engine)

    def get_test_db():
        with TestSession() as db:
            yield db

    # Use the test database instead of webhooks.db.
    app.dependency_overrides[get_db] = get_test_db
    yield TestClient(app)
    app.dependency_overrides.clear()
    engine.dispose()


VALID = {"id": "evt_123", "type": "lead.created", "payload": {"name": "Sara"}}


def test_create_event(client):
    response = client.post("/events", json=VALID)

    assert response.status_code == 201
    data = response.json()
    assert data["id"] == "evt_123"
    assert data["type"] == "lead.created"
    assert data["payload"] == {"name": "Sara"}
    assert data["status"] == "pending"
    assert data["attempts"] == 0
    assert data["duplicate"] is False


def test_read_event(client):
    client.post("/events", json=VALID)

    response = client.get("/events/evt_123")

    assert response.status_code == 200
    assert response.json()["status"] == "pending"
    assert response.json()["attempts"] == 0


def test_read_missing_event(client):
    assert client.get("/events/nope").status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"type": "a", "payload": {}},
        {"id": "evt_1", "payload": {}},
        {"id": "evt_1", "type": "a"},
        {**VALID, "id": "   "},
        {**VALID, "id": 123},
        {**VALID, "id": "a/b"},
        {**VALID, "id": "x" * 101},
        {**VALID, "type": "   "},
        {**VALID, "type": "x" * 101},
        {**VALID, "payload": "not an object"},
    ],
)
def test_invalid_event_is_rejected(client, body):
    assert client.post("/events", json=body).status_code == 422


def test_duplicate_id_is_stored_once(client):
    first = client.post("/events", json=VALID)
    second = client.post("/events", json={**VALID, "payload": {"name": "changed"}})

    assert first.status_code == 201
    assert second.status_code == 200
    assert second.json()["duplicate"] is True
    assert second.json()["payload"] == {"name": "Sara"}  # the original is kept
    assert client.get("/stats").json()["pending"] == 1


def test_simultaneous_duplicates_are_stored_once(tmp_path):
    # A real file: each request needs its own connection to truly compete.
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    both_ready = threading.Barrier(2, timeout=5)

    # Hold each request just before it saves, until the other one gets there.
    event.listen(Session, "before_commit", lambda session: both_ready.wait())

    def get_test_db():
        with Session() as db:
            yield db

    app.dependency_overrides[get_db] = get_test_db
    try:
        client = TestClient(app)
        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(
                pool.map(lambda _: client.post("/events", json=VALID), range(2))
            )
        with Session() as db:
            stored = db.query(Event).count()
    finally:
        app.dependency_overrides.clear()
        engine.dispose()

    assert sorted(r.status_code for r in responses) == [200, 201]
    assert sorted(r.json()["duplicate"] for r in responses) == [False, True]
    assert stored == 1


def test_stats_starts_at_zero(client):
    assert client.get("/stats").json() == {"pending": 0, "delivered": 0, "failed": 0}


def test_stats_counts_by_status(client):
    statuses = ["pending", "delivered", "delivered", "failed"]
    with next(app.dependency_overrides[get_db]()) as db:
        for number, status in enumerate(statuses):
            db.add(
                Event(
                    id=f"evt_{number}",
                    type="a",
                    payload={},
                    status=EventStatus(status),
                )
            )
        db.commit()

    assert client.get("/stats").json() == {"pending": 1, "delivered": 2, "failed": 1}
