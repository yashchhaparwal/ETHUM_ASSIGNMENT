import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app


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


def test_create_event(client):
    body = {"type": "order.created", "payload": {"order_id": 1}}

    response = client.post("/events", json=body)

    assert response.status_code == 201
    data = response.json()
    assert data["type"] == "order.created"
    assert data["payload"] == {"order_id": 1}
    assert data["status"] == "pending"
    assert data["attempts"] == 0


def test_read_event(client):
    created = client.post("/events", json={"type": "a", "payload": {}}).json()

    response = client.get(f"/events/{created['id']}")

    assert response.status_code == 200
    assert response.json() == created


def test_read_missing_event(client):
    assert client.get("/events/999").status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"payload": {}},
        {"type": "a"},
        {"type": "   ", "payload": {}},
        {"type": "x" * 101, "payload": {}},
        {"type": "a", "payload": "not an object"},
    ],
)
def test_invalid_event_is_rejected(client, body):
    assert client.post("/events", json=body).status_code == 422
