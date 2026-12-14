# Task 3: Messy Contact Data Pipeline

Cleans a contacts CSV, rejects bad rows and merges duplicates.

## Run it

Python 3.10+. The pipeline uses only the standard library; the tests need
`pytest` (`pip install pytest`). From the `task3` folder:

```bash
python pipeline.py contacts.csv
python -m pytest
```

It writes two files into the current folder:

| File | Columns |
| --- | --- |
| `clean.csv` | `full_name, email, domain, company, updated_at` |
| `rejected.csv` | `id, reason` (`missing_email`, `invalid_email` or `invalid_date`) |

For the supplied `contacts.csv` this gives 3 clean contacts and 4 rejected rows
(ids 2, 7, 9 and 10).

## How it works

1. Check the header. If it is wrong, stop without writing anything.
2. Read one line at a time: trim every field, lowercase the email, put the name
   in Title Case and derive the domain.
3. Validate. A bad row goes straight to `rejected.csv`.
4. Merge valid rows by email. Each field remembers the date of the row it came
   from, so the newest non-empty value wins even when three or more rows share
   an email.
5. Write `clean.csv`.

## Decisions on unclear requirements

- **Dates** must be real calendar dates written exactly as `YYYY-MM-DD`.
- **Same date on two duplicates:** the later line in the file wins.
- **Malformed rows** (wrong number of columns or broken quoting) are always
  rejected. There is no "malformed" reason in the brief, so the row gets the
  email or date problem it has, or `invalid_date` if none.
- **One row per line.** A quoted field containing a line break is treated as
  malformed. This stops one stray quote from swallowing the rest of the file.
- **Undecodable bytes** do not crash the run. An email containing them is
  rejected, so two different addresses are never merged by accident.
- **Input file named like an output** (for example `clean.csv`): the program
  refuses to run instead of overwriting it.
- **Names** use Python's `str.title()`, so `McDonald` becomes `Mcdonald`.

## Complexity

For n rows and u unique emails: O(n) time and O(u) memory.

## What would change for a 5 GB file

Reading and rejecting already work line by line, so they need no change. The
problem is step 4: every unique contact is held in a Python dictionary, which
could need more memory than the machine has.

- **Merge on disk.** Upsert each valid row into a temporary SQLite table keyed
  by email, keeping the per-field dates, then write `clean.csv` by iterating
  over the table. Commit in batches (for example every 10,000 rows) for speed.
- **To run in parallel,** first split rows into files by a hash of the email.
  All duplicates then land in the same file, so the files can be merged
  independently.
- **For safety on long runs,** write outputs to temporary files and rename them
  at the end, and log progress.
