import csv
import sqlite3
from contextlib import closing
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from io import StringIO
from pathlib import Path

from flask import Flask, Response, abort, redirect, render_template, request, url_for

ROOT = Path(__file__).resolve().parent
DATABASE = ROOT / "instance" / "chairtime.db"


def connect(database):
    db = sqlite3.connect(database)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def migrate_booking_status(db):
    with db:
        db.execute("BEGIN IMMEDIATE")
        table = db.execute(
            "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'bookings'"
        ).fetchone()
        if table is None or "'no-show'" in table["sql"]:
            return

        db.execute("ALTER TABLE bookings RENAME TO bookings_before_no_show")
        db.execute(
            """CREATE TABLE bookings (
                id INTEGER PRIMARY KEY,
                stylist TEXT NOT NULL,
                client TEXT NOT NULL,
                service_id TEXT NOT NULL REFERENCES services(id),
                starts_at TEXT NOT NULL,
                ends_at TEXT NOT NULL CHECK (ends_at > starts_at),
                status TEXT NOT NULL CHECK (status IN ('scheduled', 'completed', 'cancelled', 'no-show')),
                price_cents INTEGER,
                import_overlap INTEGER NOT NULL DEFAULT 0
            )"""
        )
        columns = "id, stylist, client, service_id, starts_at, ends_at, status, price_cents, import_overlap"
        db.execute(f"INSERT INTO bookings ({columns}) SELECT {columns} FROM bookings_before_no_show")
        db.execute("DROP TABLE bookings_before_no_show")
        db.execute("CREATE INDEX bookings_by_stylist ON bookings (stylist, starts_at)")
        db.execute("CREATE INDEX bookings_by_start ON bookings (starts_at)")


def create_app(database=DATABASE):
    app = Flask(__name__)
    if Path(database).is_file():
        with closing(connect(database)) as db:
            migrate_booking_status(db)

    @app.template_filter()
    def money(cents):
        if cents is None:
            return "Missing"
        return f"{cents / 100:,.2f}"

    @app.get("/")
    def home():
        return redirect(url_for("schedule"))

    @app.route("/book", methods=["GET", "POST"])
    def book():
        form = request.form if request.method == "POST" else request.args
        error = None
        status = 200
        with closing(connect(database)) as db, db:
            services = db.execute("SELECT * FROM services ORDER BY name").fetchall()
            stylists = [row["stylist"] for row in db.execute(
                "SELECT DISTINCT stylist FROM bookings ORDER BY stylist"
            )]
            if request.method == "POST":
                stylist = form.get("stylist", "")
                client = form.get("client", "").strip()
                service = next((row for row in services if row["id"] == form.get("service")), None)
                try:
                    day = date.fromisoformat(form.get("date", ""))
                    clock = time.fromisoformat(form.get("time", ""))
                    if clock.tzinfo or clock.second or clock.microsecond:
                        raise ValueError
                    start = datetime.combine(day, clock)
                    end = start + timedelta(minutes=service["minutes"]) if service else start
                except (ValueError, OverflowError):
                    error = "Enter a valid date and time."
                if not error and (stylist not in stylists or not client or service is None):
                    error = "Choose a stylist and service and enter the client’s name."
                if not error:
                    if day.weekday() == 6:
                        error = "The salon is closed on Sundays."
                    elif clock < time(9) or end > datetime.combine(day, time(18)):
                        error = "The whole appointment must fit between 09:00 and 18:00."
                if error:
                    status = 400
                else:
                    starts_at = start.isoformat(timespec="minutes")
                    ends_at = end.isoformat(timespec="minutes")
                    db.execute("BEGIN IMMEDIATE")
                    conflict = db.execute(
                        """SELECT 1 FROM bookings
                           WHERE stylist = ? AND status != 'cancelled'
                             AND starts_at < ? AND ends_at > ?
                           LIMIT 1""",
                        (stylist, ends_at, starts_at),
                    ).fetchone()
                    if conflict:
                        error = "That stylist already has a booking during this slot."
                        status = 409
                    else:
                        db.execute(
                            """INSERT INTO bookings
                               (stylist, client, service_id, starts_at, ends_at, status, price_cents)
                               VALUES (?, ?, ?, ?, ?, 'scheduled', ?)""",
                            (stylist, client, service["id"], starts_at, ends_at, service["price_cents"]),
                        )
                        return redirect(url_for("schedule", day=day.isoformat()), code=303)
        return render_template(
            "book.html", form=form, services=services, stylists=stylists, error=error,
            today=date.today().isoformat(),
        ), status

    @app.get("/schedule")
    @app.get("/schedule/<day>")
    def schedule(day=None):
        if day is None:
            return redirect(url_for("schedule", day=request.args.get("date") or date.today().isoformat()))
        try:
            selected = date.fromisoformat(day)
            tomorrow = selected + timedelta(days=1)
        except (ValueError, OverflowError):
            abort(400, "Enter a valid schedule date.")
        with closing(connect(database)) as db:
            bookings = db.execute(
                """SELECT bookings.*, services.name AS service
                   FROM bookings JOIN services ON services.id = bookings.service_id
                   WHERE starts_at < ? AND ends_at > ?
                   ORDER BY stylist, starts_at, bookings.id""",
                (tomorrow.isoformat(), selected.isoformat() + "T00:00"),
            ).fetchall()
        return render_template("schedule.html", day=selected.isoformat(), bookings=bookings)

    @app.post("/bookings/<int:booking_id>/status")
    def change_status(booking_id):
        status = request.form.get("status")
        if status not in ("completed", "cancelled", "no-show"):
            abort(400)
        with closing(connect(database)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            booking = db.execute("SELECT starts_at, status FROM bookings WHERE id = ?", (booking_id,)).fetchone()
            if booking is None:
                abort(404)
            if booking["status"] != "scheduled":
                abort(409, "Only scheduled bookings can change status.")
            db.execute("UPDATE bookings SET status = ? WHERE id = ?", (status, booking_id))
        return redirect(url_for("schedule", day=booking["starts_at"][:10]), code=303)

    def monthly_revenue(month):
        try:
            first = date.fromisoformat(month + "-01")
            next_month = (first + timedelta(days=32)).replace(day=1)
        except (ValueError, OverflowError):
            abort(400, "Enter a valid report month.")
        with closing(connect(database)) as db:
            stylist_totals = db.execute(
                """SELECT stylist, COALESCE(SUM(price_cents), 0) AS total,
                          COUNT(*) AS completed,
                          COUNT(*) - COUNT(price_cents) AS missing
                   FROM bookings
                   WHERE status = 'completed' AND starts_at >= ? AND starts_at < ?
                   GROUP BY stylist
                   ORDER BY stylist""",
                (first.isoformat(), next_month.isoformat()),
            ).fetchall()
        totals = {
            "total": sum(row["total"] for row in stylist_totals),
            "completed": sum(row["completed"] for row in stylist_totals),
            "missing": sum(row["missing"] for row in stylist_totals),
        }
        return stylist_totals, totals

    @app.get("/revenue")
    @app.get("/revenue/<month>")
    def revenue(month=None):
        if month is None:
            return redirect(url_for("revenue", month=request.args.get("month") or date.today().isoformat()[:7]))
        stylist_totals, totals = monthly_revenue(month)
        return render_template("revenue.html", month=month, totals=totals, stylist_totals=stylist_totals)

    @app.get("/revenue/<month>.csv")
    def revenue_csv(month):
        stylist_totals, totals = monthly_revenue(month)
        output = StringIO(newline="")
        writer = csv.writer(output)
        writer.writerow(("Stylist", "Completed revenue", "Completed bookings"))
        for row in [*stylist_totals, {"stylist": "TOTAL", **totals}]:
            amount = Decimal(row["total"]) / 100
            writer.writerow((row["stylist"], f"{amount:.2f}", row["completed"]))
        return Response(
            output.getvalue(),
            mimetype="text/csv",
            headers={"Content-Disposition": f'attachment; filename="revenue-{month}.csv"'},
        )

    return app
