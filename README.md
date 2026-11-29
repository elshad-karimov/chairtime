# Chairtime

Starter files for the **OpenAI Codex Full Course (2026)** on YouTube.

This folder holds only sample data for a small hair salon. In the course, Codex turns it into a booking app (Python, Flask, SQLite, pytest), one module at a time.

- `bookings.csv`: six months of appointments (June to November 2026). All names are made up.
- `services.csv`: the salon's services, durations and prices.

The data has a few problems on purpose. Module 3 is about letting Codex find them.

Each module of the course is a commit in this repo, so you can jump to any step.

Learn more at www.appmillers.com

## Run locally

From the project directory, create the environment and import the data once.

```sh
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python import_csv.py
```

Start the owner-facing app and open <http://127.0.0.1:5000>.

```sh
.venv/bin/python -m flask --app app run
```

To see the imported bookings, select a date from June through November 2026.
New appointments start as scheduled. Use the daily schedule to complete or
cancel them, or mark them as no-shows. A no-show stays on the schedule and
keeps the time slot booked. Monthly revenue uses the appointment date and the recorded
price of completed bookings. The report counts any completed bookings whose
price is missing separately.

Run the tests with a temporary SQLite database.

```sh
.venv/bin/python -m pytest
```
