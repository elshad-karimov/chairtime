# Chairtime

Chairtime is a Flask and SQLite app for salon bookings, daily schedules, and monthly revenue.

## Setup and commands

Run from the repository root with Python 3.12.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python import_csv.py
.venv/bin/python -m flask --app app run
.venv/bin/python -m pytest
```

Import before launching. The importer creates `instance/chairtime.db` and skips a database that has already been seeded. Open `http://127.0.0.1:5000` and select a date from June through November 2026 to see sample bookings.

## Layout

- `app.py` contains the Flask app factory, routes, and shared SQLite connection helper.
- `schema.sql` defines tables, constraints, and indexes. `import_csv.py` seeds the database from `services.csv` and `bookings.csv`.
- `templates/` contains Jinja pages extending `base.html`. `tests/test_bookings.py` exercises the app with Flask's test client and a temporary seeded database.

## Coding conventions

- Reuse `connect()` for SQLite row access and foreign-key enforcement. Bind SQL parameters and keep read-then-write checks inside a `BEGIN IMMEDIATE` transaction.
- Store appointment times as local ISO strings to minute precision and prices as integer cents. Preserve missing prices as SQL `NULL` and count them separately in revenue.
- Allow adjacent bookings and ignore cancelled bookings in overlap checks. Flag existing overlaps on import. Only scheduled bookings can transition to completed or cancelled.
- Keep tests isolated by passing a temporary database to `create_app()` and temporary CSV fixtures to `import_csvs()`.

## Done means
- Every new business rule gets its own pytest test, named after the rule.
- Run the full test suite before you say you're done, and report the pass count.
- Add one dated line to `CHANGELOG.md` describing the change for the salon owner, in plain English.
