# Task 4: Webhook Ingestion Service

Receives events over HTTP, stores them in SQLite and forwards them in the
background, with retries. Built with FastAPI and SQLAlchemy.

## Run it

Python 3.10+. From the `task4` folder:

```bash
python -m venv .venv
.venv\Scripts\activate             # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m uvicorn app.main:app
```

The server runs at http://127.0.0.1:8000, with interactive docs at `/docs`.
`webhooks.db` is created in the folder you start from, so always start from
`task4`.

```bash
python -m pytest
```

Tests mock all HTTP calls and never wait for real backoff delays.

## API

| Request | Response |
| --- | --- |
| `POST /events` | 201 for a new event, 200 with `"duplicate": true` for a repeated id, 422 for a bad body |
| `GET /events/{id}` | The event with `status`, `attempts`, `last_error` and `next_attempt_at`; 404 if unknown |
| `GET /stats` | `{"pending": 0, "delivered": 0, "failed": 0}` |
| `GET /health` | `{"status": "ok"}` |
| `GET /events/failed/summary` | `{"summary": "..."}`, written by Gemini (see below) |

Body of `POST /events`:

```json
{"id": "evt_123", "type": "lead.created", "payload": {"name": "Sara"}}
```

- `id`: 1 to 100 characters: letters, digits and `_ . : -`, starting with a
  letter or digit.
- `type`: 1 to 100 characters.
- `payload`: any JSON object.

Try it in PowerShell (run it twice to see the duplicate response):

```powershell
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/events `
  -ContentType application/json `
  -Body '{"id":"evt_123","type":"lead.created","payload":{"name":"Sara"}}'
Invoke-RestMethod http://127.0.0.1:8000/events/evt_123
Invoke-RestMethod http://127.0.0.1:8000/stats
```

Or with curl (macOS, Linux, Git Bash):

```bash
curl -i -X POST http://127.0.0.1:8000/events \
  -H "Content-Type: application/json" \
  -d '{"id":"evt_123","type":"lead.created","payload":{"name":"Sara"}}'
curl http://127.0.0.1:8000/stats
```

Failed attempts are logged in the server terminal.

## Delivery and retries

A background thread checks the database every second and sends each due
event (`id`, `type` and `payload`) as JSON to
`https://httpbin.org/status/200,500,503`.

- A 2xx response marks the event `delivered`.
- Any other response, or a network error, schedules a retry after about 2, 4, 8
  and 16 seconds, plus up to 50% random jitter.
- After the fifth failed attempt the event is `failed`.

## Failure summary (bonus, Gemini)

`GET /events/failed/summary` asks Google Gemini to describe the 20 most
recently received `failed` events in plain English.

1. Create a free API key at https://aistudio.google.com/apikey.
2. Create `task4/.env` (it is ignored by Git) containing:

   ```
   GEMINI_API_KEY=your-key-here
   ```

3. Start the server with that file:

   ```bash
   python -m uvicorn app.main:app --env-file .env
   ```

`GEMINI_MODEL` optionally overrides the default, `gemini-3.5-flash-lite`.

| Situation | Response |
| --- | --- |
| No failed events | 200, without calling Gemini |
| `GEMINI_API_KEY` not set | 503 |
| Gemini error or empty reply | 502 |
| Gemini timeout | 504 |

Only each event's id, type, attempt count and last error are sent, never the
payload. That text is passed as data, with instructions telling the model not
to obey anything in it. This lowers the risk of prompt injection but cannot
remove it, so treat the summary as untrusted text. Google may use free-tier
content to improve its products, so do not send real customer data.

## Design choices

- **Duplicates:** `id` is the primary key. The service inserts first and treats
  a refusal as a duplicate, so two simultaneous requests cannot both succeed.
  The first version of the event is kept.
- **Restarts:** the database is the queue. An event stays `pending` until its
  result is saved, so a new process simply picks it up.
- **No transaction is held during an HTTP call,** so a slow destination does
  not lock the database.
- **At-least-once delivery:** if the process stops after sending but before
  saving, the event is sent again. Receivers should tolerate duplicates.

## Three changes before production

1. **Authenticate senders.** Anyone who can reach the service can post events.
   I would verify an HMAC signature on each request, limit the body size and
   require HTTPS.
2. **Scale delivery safely.** One thread sends one event at a time, so a slow
   destination delays the rest, and a second server process could send the same
   event twice. I would move to PostgreSQL and separate workers that claim rows
   with `SELECT ... FOR UPDATE SKIP LOCKED` and a time-limited lease.
3. **Make failures visible and recoverable.** I would add structured logs,
   metrics and alerts for the backlog and failure rate, an endpoint to replay
   `failed` events, and database migrations (there are none today).

## Layout

| File | Purpose |
| --- | --- |
| `app/main.py` | FastAPI app, routes, worker startup |
| `app/delivery.py` | Background worker and retry logic |
| `app/summary.py` | Gemini summary of failed events |
| `app/models.py` | `events` table |
| `app/schemas.py` | Request and response shapes |
| `app/database.py` | Engine and sessions |
| `tests/test_events.py` | Validation, duplicates, stats |
| `tests/test_delivery.py` | Delivery, retries, restart |
| `tests/test_summary.py` | Failure summary, with Gemini mocked |
| `tests/test_health.py` | Health check |

All times are stored in UTC without a time zone.
