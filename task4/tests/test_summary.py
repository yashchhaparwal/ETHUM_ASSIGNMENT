"""Tests for GET /events/failed/summary. Gemini is never really called.

The real Google SDK is used, with its network layer replaced, so the tests also
check the request we would send and how its replies are read.
"""

import json
from datetime import datetime, timedelta

import httpx2
import pytest
from fastapi.testclient import TestClient
from google import genai
from google.genai import types
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import summary
from app.database import Base, get_db
from app.main import app
from app.models import Event, EventStatus

URL = "/events/failed/summary"


class FakeGemini:
    """Stands in for Google's servers."""

    def __init__(self):
        self.text = "Most failures were HTTP 503."
        self.status_code = 200
        self.error = None  # an exception to raise instead of replying
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        if self.error:
            raise self.error
        if self.status_code != 200:
            error = {"code": self.status_code, "message": "secret detail"}
            return httpx2.Response(self.status_code, json={"error": error})
        content = {"role": "model", "parts": [{"text": self.text}]}
        return httpx2.Response(200, json={"candidates": [{"content": content}]})

    def sent_data(self):
        """The JSON data inside the last request."""
        body = json.loads(self.requests[-1].content)
        return json.loads(body["contents"][0]["parts"][0]["text"])


@pytest.fixture
def gemini(monkeypatch):
    fake = FakeGemini()

    def create_fake_client(api_key):
        http = httpx2.Client(transport=httpx2.MockTransport(fake))
        options = types.HttpOptions(httpx_client=http)
        return genai.Client(api_key=api_key, http_options=options)

    monkeypatch.setattr(summary, "create_client", create_fake_client)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    return fake


@pytest.fixture
def sessions():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine)
    engine.dispose()


@pytest.fixture
def client(sessions):
    def get_test_db():
        with sessions() as db:
            yield db

    app.dependency_overrides[get_db] = get_test_db
    yield TestClient(app)
    app.dependency_overrides.clear()


def add_event(sessions, number, status=EventStatus.failed):
    with sessions.begin() as db:
        db.add(
            Event(
                id=f"evt_{number:03d}",
                type="lead.created",
                payload={"email": "private@example.com"},
                status=status,
                attempts=5,
                last_error="HTTP 503",
                created_at=datetime(2030, 1, 1) + timedelta(minutes=number),
            )
        )


def test_returns_the_summary_from_gemini(sessions, client, gemini):
    add_event(sessions, 1)

    response = client.get(URL)

    assert response.status_code == 200
    assert response.json() == {"summary": "Most failures were HTTP 503."}
    assert "gemini-3.5-flash-lite:generateContent" in str(gemini.requests[0].url)


def test_sends_only_the_fields_needed(sessions, client, gemini):
    add_event(sessions, 1)

    client.get(URL)

    assert gemini.sent_data()["events"] == [
        {
            "id": "evt_001",
            "type": "lead.created",
            "attempts": 5,
            "last_error": "HTTP 503",
        }
    ]
    assert b"private@example.com" not in gemini.requests[0].content


def test_model_can_be_configured(sessions, client, gemini, monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "some-other-model")
    add_event(sessions, 1)

    client.get(URL)

    assert "some-other-model:generateContent" in str(gemini.requests[0].url)


def test_no_failed_events_does_not_call_gemini(
    sessions, client, gemini, monkeypatch
):
    monkeypatch.delenv("GEMINI_API_KEY")  # not even a key is needed
    add_event(sessions, 1, status=EventStatus.delivered)

    response = client.get(URL)

    assert response.status_code == 200
    assert response.json() == {"summary": "No events have failed."}
    assert gemini.requests == []


def test_missing_api_key(sessions, client, gemini, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")
    add_event(sessions, 1)

    response = client.get(URL)

    assert response.status_code == 503
    assert response.json() == {"detail": "GEMINI_API_KEY is not set"}
    assert gemini.requests == []


@pytest.mark.parametrize("status_code", [400, 429, 500])
def test_gemini_api_failure(sessions, client, gemini, status_code, caplog):
    gemini.status_code = status_code
    add_event(sessions, 1)

    response = client.get(URL)

    assert response.status_code == 502
    assert str(status_code) in response.json()["detail"]
    # Neither Google's message nor the key is passed on.
    for text in (response.text, caplog.text):
        assert "secret detail" not in text
        assert "test-key" not in text


def test_network_failure(sessions, client, gemini):
    gemini.error = httpx2.ConnectError("no network")
    add_event(sessions, 1)

    assert client.get(URL).status_code == 502


def test_gemini_timeout(sessions, client, gemini):
    gemini.error = httpx2.ReadTimeout("too slow")
    add_event(sessions, 1)

    response = client.get(URL)

    assert response.status_code == 504
    assert response.json() == {"detail": "Gemini did not answer in time"}


@pytest.mark.parametrize("empty", ["", "   "])
def test_empty_gemini_response(sessions, client, gemini, empty):
    gemini.text = empty
    add_event(sessions, 1)

    response = client.get(URL)

    assert response.status_code == 502
    assert response.json() == {"detail": "Gemini returned an empty response"}


def test_only_the_latest_20_failed_events_are_sent(sessions, client, gemini):
    for number in range(1, 26):
        add_event(sessions, number)
    add_event(sessions, 99, status=EventStatus.pending)  # newest, but not failed

    client.get(URL)

    sent = [event["id"] for event in gemini.sent_data()["events"]]
    assert sent == [f"evt_{number:03d}" for number in range(25, 5, -1)]
