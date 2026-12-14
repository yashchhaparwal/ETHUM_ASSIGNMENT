"""Tests for background delivery. No real HTTP requests and no real waiting."""

import itertools
import json
import threading
from datetime import datetime, timedelta

import httpx2
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app import main
from app.database import Base, get_db
from app.delivery import DESTINATION_URL, DeliveryWorker, retry_delay
from app.models import Event, EventStatus


class FakeClock:
    """A clock that only moves when a test moves it."""

    def __init__(self):
        self.now = datetime(2030, 1, 1, 12, 0, 0)

    def __call__(self):
        return self.now


class FakeDestination:
    """Stands in for httpbin: records each request and gives a chosen reply."""

    def __init__(self, reply=200):
        self.reply = reply  # a status code, or an exception to raise
        self.requests = []

    def __call__(self, request):
        self.requests.append(request)
        if isinstance(self.reply, BaseException):
            raise self.reply
        return httpx2.Response(self.reply)


def mock_client(handler):
    return httpx2.Client(transport=httpx2.MockTransport(handler))


@pytest.fixture
def engine(tmp_path):
    # A real file, so the data outlives any one engine (needed for restarts).
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture
def sessions(engine):
    return sessionmaker(bind=engine)


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def destination():
    return FakeDestination()


@pytest.fixture
def worker(sessions, clock, destination):
    """A worker that tests drive by hand with run_once() (no thread)."""
    return DeliveryWorker(
        sessions,
        mock_client(destination),
        clock=clock,
        random_fraction=lambda: 0.0,
    )


event_numbers = itertools.count(1)


def add_event(sessions, **values):
    event_id = f"evt_{next(event_numbers):03d}"
    with sessions.begin() as db:
        db.add(Event(id=event_id, type="test", payload={"order_id": 1}, **values))
    return event_id


def load(sessions, event_id):
    with sessions() as db:
        return db.get(Event, event_id)


def test_successful_delivery_marks_event_delivered(sessions, worker, destination):
    event_id = add_event(sessions)

    worker.run_once()

    request = destination.requests[0]
    assert request.method == "POST"
    assert str(request.url) == DESTINATION_URL
    assert json.loads(request.content) == {
        "id": event_id,
        "type": "test",
        "payload": {"order_id": 1},
    }
    event = load(sessions, event_id)
    assert event.status == EventStatus.delivered
    assert event.attempts == 1
    assert event.next_attempt_at is None


def test_whole_event_is_forwarded_on_every_attempt(
    sessions, worker, destination, clock
):
    """Regression test: only the payload used to be sent."""
    body = {"id": "evt_123", "type": "lead.created", "payload": {"name": "John"}}
    with sessions.begin() as db:
        db.add(Event(**body))

    destination.reply = 503
    worker.run_once()
    clock.now += timedelta(hours=1)
    destination.reply = 200
    worker.run_once()

    sent = [json.loads(request.content) for request in destination.requests]
    assert sent == [body, body]  # the first try and the retry


@pytest.mark.parametrize("status_code", [500, 503])
def test_failed_response_schedules_a_retry(
    sessions, worker, destination, clock, status_code
):
    destination.reply = status_code
    event_id = add_event(sessions)

    worker.run_once()

    event = load(sessions, event_id)
    assert event.status == EventStatus.pending
    assert event.attempts == 1
    assert event.last_error == f"HTTP {status_code}"
    assert event.next_attempt_at == clock.now + timedelta(seconds=2)


def test_network_error_schedules_a_retry(sessions, worker, destination):
    destination.reply = httpx2.ConnectError("connection refused")
    event_id = add_event(sessions)

    worker.run_once()

    event = load(sessions, event_id)
    assert event.status == EventStatus.pending
    assert event.attempts == 1
    assert event.last_error == "ConnectError: connection refused"
    assert event.next_attempt_at is not None


def test_retry_delays_double_each_time(sessions, worker, destination, clock):
    destination.reply = 500
    event_id = add_event(sessions)
    delays = []

    for _ in range(4):
        worker.run_once()
        next_attempt_at = load(sessions, event_id).next_attempt_at
        delays.append((next_attempt_at - clock.now).total_seconds())
        clock.now = next_attempt_at

    assert delays == [2, 4, 8, 16]


def test_jitter_is_added_to_the_delay(sessions, worker, destination, clock):
    assert retry_delay(1, 0.0) == timedelta(seconds=2)
    assert retry_delay(1, 0.5) == timedelta(seconds=2.5)
    assert retry_delay(1, 1.0) == timedelta(seconds=3)

    destination.reply = 500
    worker.random_fraction = lambda: 0.5
    event_id = add_event(sessions)

    worker.run_once()

    event = load(sessions, event_id)
    assert event.next_attempt_at == clock.now + timedelta(seconds=2.5)


def test_event_fails_after_five_attempts(sessions, worker, destination, clock):
    destination.reply = 503
    event_id = add_event(sessions)

    for _ in range(8):  # more passes than the limit
        worker.run_once()
        clock.now += timedelta(hours=1)

    event = load(sessions, event_id)
    assert event.status == EventStatus.failed
    assert event.attempts == 5
    assert event.next_attempt_at is None
    assert len(destination.requests) == 5


def test_future_retry_time_is_respected(sessions, worker, destination, clock):
    retry_at = clock.now + timedelta(seconds=60)
    add_event(sessions, attempts=1, next_attempt_at=retry_at)

    clock.now = retry_at - timedelta(microseconds=1)
    worker.run_once()
    assert destination.requests == []

    clock.now = retry_at
    worker.run_once()
    assert len(destination.requests) == 1


def test_delivered_event_is_not_sent_again(sessions, worker, destination, clock):
    add_event(sessions)

    worker.run_once()
    clock.now += timedelta(days=1)
    worker.run_once()

    assert len(destination.requests) == 1


def test_unexpected_error_does_not_block_other_events(sessions, worker):
    def handler(request):
        if not handler.broken_once:
            handler.broken_once = True
            raise RuntimeError("boom")
        return httpx2.Response(200)

    handler.broken_once = False
    worker.client = mock_client(handler)
    first, second = add_event(sessions), add_event(sessions)

    worker.run_once()

    assert load(sessions, first).last_error == "RuntimeError: boom"
    assert load(sessions, second).status == EventStatus.delivered


def test_event_is_not_stranded_if_worker_dies_mid_delivery(
    sessions, worker, destination
):
    class ProcessKilled(BaseException):
        """Not an Exception, so nothing in the worker can catch it."""

    destination.reply = ProcessKilled()
    event_id = add_event(sessions)
    with pytest.raises(ProcessKilled):
        worker.run_once()

    assert load(sessions, event_id).status == EventStatus.pending

    destination.reply = 200
    worker.run_once()
    assert load(sessions, event_id).status == EventStatus.delivered


def use_test_app(monkeypatch, engine, sessions, handler):
    """Point the real app, including its startup code, at the test database."""

    def get_test_db():
        with sessions() as db:
            yield db

    monkeypatch.setattr(main, "engine", engine)
    monkeypatch.setitem(main.app.dependency_overrides, get_db, get_test_db)
    monkeypatch.setattr(
        main,
        "build_worker",
        lambda: DeliveryWorker(sessions, mock_client(handler), poll_interval=0.01),
    )


def test_pending_events_are_delivered_after_restart(monkeypatch, engine, sessions):
    due = add_event(sessions)
    later = add_event(sessions, attempts=1, next_attempt_at=datetime(2999, 1, 1))
    engine.dispose()  # drop every connection, as a stopped process would
    sent = threading.Event()

    def handler(request):
        sent.set()
        return httpx2.Response(200)

    use_test_app(monkeypatch, engine, sessions, handler)

    with TestClient(main.app):  # "with" runs startup and shutdown
        assert sent.wait(timeout=5)

    assert load(sessions, due).status == EventStatus.delivered
    assert load(sessions, later).status == EventStatus.pending
    assert load(sessions, later).attempts == 1


def test_post_does_not_wait_for_delivery(monkeypatch, engine, sessions):
    started, release, finished = (threading.Event() for _ in range(3))

    def slow_handler(request):
        started.set()
        release.wait(timeout=5)  # the destination hangs until we let go
        finished.set()
        return httpx2.Response(200)

    use_test_app(monkeypatch, engine, sessions, slow_handler)

    with TestClient(main.app) as client:
        try:
            body = {"id": "evt_slow", "type": "a", "payload": {}}
            response = client.post("/events", json=body)
            assert response.status_code == 201
            assert started.wait(timeout=5)

            # The request to the destination is still hanging.
            event_id = response.json()["id"]
            assert client.get(f"/events/{event_id}").json()["status"] == "pending"
            assert not finished.is_set()
        finally:
            release.set()
