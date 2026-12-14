"""Background delivery of pending events, with retries.

The events table is the queue. Nothing is kept in memory between passes, so
pending events are picked up again after a restart.

Delivery is "at least once": if the process stops after sending but before
saving the result, the event is sent again.
"""

import logging
import random
import threading
from collections.abc import Callable
from datetime import datetime, timedelta

import httpx2
from sqlalchemy import or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from app.models import Event, EventStatus, utc_now

DESTINATION_URL = "https://httpbin.org/status/200,500,503"
MAX_ATTEMPTS = 5
BASE_DELAY_SECONDS = 2.0
JITTER_RATIO = 0.5  # add up to 50% of the delay at random
POLL_INTERVAL_SECONDS = 1.0
REQUEST_TIMEOUT_SECONDS = 10.0
BATCH_SIZE = 100

logger = logging.getLogger(__name__)


def retry_delay(attempts: int, random_fraction: float) -> timedelta:
    """How long to wait after failed attempt number `attempts` (1, 2, 3...).

    The wait doubles each time. The jitter (random_fraction is 0 to 1) stops
    many failed events from all retrying at the same moment.
    """
    seconds = BASE_DELAY_SECONDS * 2 ** (attempts - 1)
    return timedelta(seconds=seconds * (1 + JITTER_RATIO * random_fraction))


class DeliveryWorker:
    """Sends due events one at a time, on a single background thread."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        client: httpx2.Client,
        # Tests replace these to control time and randomness.
        clock: Callable[[], datetime] = utc_now,
        random_fraction: Callable[[], float] = random.random,
        poll_interval: float = POLL_INTERVAL_SECONDS,
    ):
        self.session_factory = session_factory
        self.client = client
        self.clock = clock
        self.random_fraction = random_fraction
        self.poll_interval = poll_interval
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._run, name="delivery-worker", daemon=True
        )

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        """Finish the delivery in progress, then stop."""
        self._stop.set()
        self._thread.join(timeout=REQUEST_TIMEOUT_SECONDS + 5)
        self.client.close()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.run_once()
            except Exception:
                # For example, the database is locked. Keep the worker alive.
                logger.exception("Delivery pass failed; will try again")
            self._stop.wait(self.poll_interval)

    def run_once(self) -> None:
        """Try every event that is due now."""
        for event_id in self._due_event_ids():
            if self._stop.is_set():
                break
            try:
                self._deliver(event_id)
            except Exception:
                # One broken event must not block the ones behind it.
                logger.exception("Could not process event %s", event_id)

    def _due_event_ids(self) -> list[str]:
        query = (
            select(Event.id)
            .where(
                Event.status == EventStatus.pending,
                or_(
                    Event.next_attempt_at.is_(None),
                    Event.next_attempt_at <= self.clock(),
                ),
            )
            .order_by(Event.created_at, Event.id)  # oldest first
            .limit(BATCH_SIZE)
        )
        with self.session_factory() as db:
            return list(db.scalars(query))

    def _deliver(self, event_id: str) -> None:
        with self.session_factory() as db:
            event = db.get(Event, event_id)
            if event is None or event.status != EventStatus.pending:
                return
            body = {"id": event.id, "type": event.type, "payload": event.payload}
            attempts = event.attempts

        # No session is open here: a slow request must not hold a transaction.
        error = self._send(body)

        self._record_result(event_id, attempts + 1, error)

    def _send(self, body: dict) -> str | None:
        """POST the event. Return None on success, else what went wrong."""
        try:
            response = self.client.post(DESTINATION_URL, json=body)
        except httpx2.HTTPError as exc:  # timeouts, refused connections, etc.
            return f"{type(exc).__name__}: {exc}"
        except Exception as exc:
            # A bug or an unsendable event. Count it, so it can't loop forever.
            logger.exception("Unexpected error while sending")
            return f"{type(exc).__name__}: {exc}"

        # post() does not raise for 500 or 503, so check the status ourselves.
        if not response.is_success:
            return f"HTTP {response.status_code}"
        return None

    def _record_result(self, event_id: str, attempts: int, error: str | None) -> None:
        changes = {"attempts": attempts, "next_attempt_at": None}
        if error is None:
            changes["status"] = EventStatus.delivered
        else:
            logger.warning("Event %s attempt %s failed: %s", event_id, attempts, error)
            changes["last_error"] = error
            if attempts >= MAX_ATTEMPTS:
                changes["status"] = EventStatus.failed
            else:
                delay = retry_delay(attempts, self.random_fraction())
                changes["next_attempt_at"] = self.clock() + delay

        # begin() commits on success and rolls back on error.
        with self.session_factory.begin() as db:
            db.execute(
                update(Event)
                # Never overwrite an event that is already finished.
                .where(Event.id == event_id, Event.status == EventStatus.pending)
                .values(**changes)
            )
