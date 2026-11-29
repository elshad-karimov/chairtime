import csv
from contextlib import closing
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

from app import DATABASE, ROOT, connect, migrate_booking_status


def unique_rows(path):
    seen = set()
    with path.open(newline="", encoding="utf-8-sig") as source:
        for row in csv.DictReader(source):
            values = tuple(row.values())
            if values not in seen:
                seen.add(values)
                yield row


def price_cents(value):
    return int(Decimal(value) * 100) if value.strip() else None


def import_csvs(database=DATABASE, source=ROOT):
    Path(database).parent.mkdir(parents=True, exist_ok=True)
    with closing(connect(database)) as db, db:
        db.executescript((ROOT / "schema.sql").read_text())
        migrate_booking_status(db)
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM csv_import").fetchone():
            return "CSV import already completed."

        durations = {}
        for row in unique_rows(source / "services.csv"):
            minutes = int(row["minutes"])
            durations[row["service_id"]] = minutes
            db.execute(
                "INSERT INTO services VALUES (?, ?, ?, ?)",
                (row["service_id"], row["name"], minutes, price_cents(row["price"])),
            )

        count = 0
        for row in unique_rows(source / "bookings.csv"):
            start = datetime.fromisoformat(f"{row['date']}T{row['time']}")
            end = start + timedelta(minutes=durations[row["service_id"]])
            db.execute(
                """INSERT INTO bookings
                   (id, stylist, client, service_id, starts_at, ends_at, status, price_cents)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (int(row["booking_id"]), row["stylist"], row["client"], row["service_id"],
                 start.isoformat(timespec="minutes"), end.isoformat(timespec="minutes"),
                 row["status"], price_cents(row["price"])),
            )
            count += 1

        flagged = db.execute(
            """UPDATE bookings AS booking SET import_overlap = 1
               WHERE booking.status != 'cancelled' AND EXISTS (
                   SELECT 1 FROM bookings AS other
                   WHERE other.id != booking.id AND other.stylist = booking.stylist
                     AND other.status != 'cancelled'
                     AND other.starts_at < booking.ends_at
                     AND other.ends_at > booking.starts_at
               )"""
        ).rowcount
        db.execute("INSERT INTO csv_import VALUES (1)")
    return f"Imported {len(durations)} services and {count} bookings. Flagged {flagged} bookings with overlaps."


if __name__ == "__main__":
    print(import_csvs())
