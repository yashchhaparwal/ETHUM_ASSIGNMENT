# Task 4: Webhook Ingestion Service

FastAPI + SQLite + SQLAlchemy.

**Stage 1 (done):** project setup, `Event` table, `GET /health`.
**Stage 2 (done):** `POST /events` saves an event, `GET /events/{id}` reads it.
Delivering events is not implemented yet.

## Setup

Run from the `task4` folder (PowerShell):

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
```

## Run

```powershell
.\.venv\Scripts\python -m uvicorn app.main:app --reload
```

- Health check: http://127.0.0.1:8000/health
- Interactive API docs: http://127.0.0.1:8000/docs

On startup the app creates `webhooks.db` and its tables.

## Test

```powershell
.\.venv\Scripts\python -m pytest
```

## Layout

| File | Purpose |
| --- | --- |
| `app/database.py` | Engine, sessions, base class |
| `app/models.py` | `Event` table |
| `app/schemas.py` | API request/response shapes |
| `app/main.py` | FastAPI app and routes |
| `tests/test_health.py` | Health endpoint test |
| `tests/test_events.py` | Event endpoint tests |
| `pytest.ini` | Lets tests import `app` |

## Notes

- All datetimes are stored as UTC without time zone information.
- There are no migrations. If you change a model, delete `webhooks.db` so it
  is recreated.
