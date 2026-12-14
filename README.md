# ETHUM Dev Intern Assessment

All four tasks are written in Python. Python 3.10 or newer is needed (developed
on 3.13).

| Folder | Task | Details |
| --- | --- | --- |
| [task1/](task1/) | Rebuild the word from "letter follows letter" rules | [README](task1/README.md) |
| [task2/](task2/) | Sliding-window API rate limiter | [README](task2/README.md) |
| [task3/](task3/) | Contact data cleaning pipeline (CLI) | [README](task3/README.md) |
| [task4/](task4/) | Webhook ingestion service (FastAPI + SQLite) | [README](task4/README.md) |

Run every command from inside the task's own folder. Running `pytest` from the
repository root does not work, because tasks share test file names.

## Tasks 1 to 3

They use only the standard library. `pytest` is needed for the tests:

```bash
pip install pytest
```

```bash
cd task1
python -m pytest
```

```bash
cd task2
python -m pytest
```

```bash
cd task3
python pipeline.py contacts.csv    # writes clean.csv and rejected.csv
python -m pytest
```

## Task 4

```bash
cd task4
python -m venv .venv
.venv\Scripts\activate             # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
python -m pytest
python -m uvicorn app.main:app
```

Then open http://127.0.0.1:8000/docs.
