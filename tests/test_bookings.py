import csv
import re
from contextlib import closing
from io import StringIO

import pytest

from app import ROOT, connect, create_app
from import_csv import import_csvs


@pytest.fixture
def seeded_app(tmp_path):
    (tmp_path / "services.csv").write_text(
        "service_id,name,minutes,price\nS1,Cut,30,40.00\n"
    )
    (tmp_path / "bookings.csv").write_text(
        "booking_id,date,time,stylist,client,service_id,price,status\n"
        "1,2026-06-01,09:00,Aisha,Sam,S1,30.50,completed\n"
        "1,2026-06-01,09:00,Aisha,Sam,S1,30.50,completed\n"
        "2,2026-06-01,09:15,Aisha,Jamie,S1,,completed\n"
        "3,2026-06-01,10:00,Aisha,Taylor,S1,90.00,cancelled\n"
        "4,2026-06-01,09:00,Leo,Casey,S1,20.25,completed\n"
        "5,2026-07-01,09:00,Aisha,Robin,S1,60.00,completed\n"
    )
    database = tmp_path / "test.db"
    import_csvs(database, tmp_path)
    app = create_app(database)
    app.testing = True
    return app.test_client(), database


def book(client, time, stylist="Aisha", day="2026-06-01"):
    return client.post("/book", data={
        "date": day, "time": time, "stylist": stylist,
        "service": "S1", "client": "New Client",
    })


def test_same_stylist_cannot_double_book(seeded_app):
    client, database = seeded_app
    assert book(client, "09:30").status_code == 409
    assert book(client, "09:00").status_code == 409
    assert book(client, "09:30", "Leo").status_code == 303
    assert book(client, "09:45").status_code == 303
    assert book(client, "10:15").status_code == 303
    assert book(client, "10:30").status_code == 409
    with closing(connect(database)) as db:
        assert db.execute("SELECT COUNT(*) FROM bookings").fetchone()[0] == 8


def test_bookings_are_rejected_on_sundays(seeded_app):
    client, _ = seeded_app
    response = book(client, "10:00", day="2026-06-07")
    assert response.status_code == 400
    assert b"The salon is closed on Sundays." in response.data


@pytest.mark.parametrize("start_time", ["08:59", "17:31", "18:00", "23:45"])
def test_whole_appointment_must_fit_within_business_hours(seeded_app, start_time):
    client, _ = seeded_app
    response = book(client, start_time, day="2026-06-06")
    assert response.status_code == 400
    assert b"The whole appointment must fit between 09:00 and 18:00." in response.data


@pytest.mark.parametrize("start_time", ["09:00", "17:30"])
def test_bookings_can_start_at_opening_or_end_at_closing(seeded_app, start_time):
    client, _ = seeded_app
    assert book(client, start_time, day="2026-06-06").status_code == 303


def test_monthly_revenue_counts_only_priced_completed_bookings(seeded_app):
    client, _ = seeded_app
    assert book(client, "11:00").status_code == 303
    assert book(client, "12:00").status_code == 303
    schedule = client.get("/schedule/2026-06-01")
    assert b"Mark completed" in schedule.data
    june = client.get("/revenue/2026-06")
    assert b"revenue <strong>50.75</strong>" in june.data
    assert b"missing prices <strong>1</strong>" in june.data
    assert client.post("/bookings/6/status", data={"status": "completed"}).status_code == 303
    assert client.post("/bookings/7/status", data={"status": "cancelled"}).status_code == 303
    assert b"revenue <strong>90.75</strong>" in client.get("/revenue/2026-06").data
    assert b"revenue <strong>60.00</strong>" in client.get("/revenue/2026-07").data
    assert book(client, "12:00").status_code == 303


def test_monthly_revenue_groups_completed_bookings_by_stylist(seeded_app):
    client, _ = seeded_app
    assert book(client, "11:00").status_code == 303
    assert book(client, "12:00").status_code == 303
    assert client.post("/bookings/7/status", data={"status": "no-show"}).status_code == 303

    def stylist_rows(month):
        response = client.get(f"/revenue/{month}")
        assert response.status_code == 200
        return re.findall(
            r'<th scope="row">([^<]+)</th>\s*<td>([^<]+)</td>\s*<td>(\d+)</td>',
            response.get_data(as_text=True),
        )

    assert stylist_rows("2026-06") == [("Aisha", "30.50", "2"), ("Leo", "20.25", "1")]
    assert stylist_rows("2026-07") == [("Aisha", "60.00", "1")]
    assert stylist_rows("2026-08") == []


def test_revenue_csv_groups_completed_bookings_for_selected_month_and_totals_them(seeded_app):
    client, _ = seeded_app
    assert book(client, "11:00").status_code == 303
    assert book(client, "12:00").status_code == 303
    assert client.post("/bookings/7/status", data={"status": "no-show"}).status_code == 303

    response = client.get("/revenue/2026-06.csv")
    assert response.status_code == 200
    assert response.mimetype == "text/csv"
    assert response.headers["Content-Disposition"] == 'attachment; filename="revenue-2026-06.csv"'
    assert list(csv.reader(StringIO(response.get_data(as_text=True)))) == [
        ["Stylist", "Completed revenue", "Completed bookings"],
        ["Aisha", "30.50", "2"],
        ["Leo", "20.25", "1"],
        ["TOTAL", "50.75", "3"],
    ]


def test_revenue_csv_preserves_stylist_names_and_exports_plain_decimal_amounts(seeded_app):
    client, database = seeded_app
    with closing(connect(database)) as db, db:
        db.execute('UPDATE bookings SET stylist = ?, price_cents = ? WHERE id = 4', ('Léo, Jr.', 102025))

    response = client.get("/revenue/2026-06.csv")
    assert list(csv.reader(StringIO(response.get_data(as_text=True))))[2:] == [
        ["Léo, Jr.", "1020.25", "1"],
        ["TOTAL", "1050.75", "3"],
    ]


def test_revenue_csv_includes_zero_totals_for_month_without_completed_bookings(seeded_app):
    client, _ = seeded_app
    response = client.get("/revenue/2026-08.csv")
    assert response.status_code == 200
    assert list(csv.reader(StringIO(response.get_data(as_text=True)))) == [
        ["Stylist", "Completed revenue", "Completed bookings"],
        ["TOTAL", "0.00", "0"],
    ]


def test_revenue_csv_rejects_invalid_report_month(seeded_app):
    client, _ = seeded_app
    assert client.get("/revenue/2026-13.csv").status_code == 400


def test_monthly_revenue_links_to_csv_for_selected_month(seeded_app):
    client, _ = seeded_app
    response = client.get("/revenue?month=2026-07", follow_redirects=True)
    assert response.status_code == 200
    assert b'href="/revenue/2026-07.csv"' in response.data


def test_import_preserves_missing_price_and_flags_overlaps(seeded_app, tmp_path):
    client, database = seeded_app
    assert import_csvs(database, tmp_path) == "CSV import already completed."
    with closing(connect(database)) as db:
        rows = db.execute("SELECT id, price_cents, import_overlap FROM bookings ORDER BY id").fetchall()
    assert [tuple(row) for row in rows] == [
        (1, 3050, 1), (2, None, 1), (3, 9000, 0), (4, 2025, 0), (5, 6000, 0),
    ]
    assert client.get("/schedule/2026-06-01").data.count(b"Imported overlap") == 2


def test_no_show_stays_on_schedule_and_blocks_slot(seeded_app):
    client, _ = seeded_app
    assert book(client, "11:00").status_code == 303
    schedule = client.get("/schedule/2026-06-01")
    assert b'value="no-show">Mark no-show' in schedule.data
    response = client.post("/bookings/6/status", data={"status": "no-show"}, follow_redirects=True)
    assert response.status_code == 200
    assert b"No-show" in response.data
    assert b"New Client" in response.data
    assert b"Mark no-show" not in response.data
    for status in ("completed", "cancelled", "no-show"):
        assert client.post("/bookings/6/status", data={"status": status}).status_code == 409
    assert book(client, "11:00").status_code == 409
    assert book(client, "11:30").status_code == 303
    june = client.get("/revenue/2026-06")
    assert b"revenue <strong>50.75</strong>" in june.data
    assert b"missing prices <strong>1</strong>" in june.data


def test_existing_database_accepts_no_show_without_reimport(tmp_path):
    database = tmp_path / "legacy.db"
    with closing(connect(database)) as db, db:
        db.executescript((ROOT / "schema.sql").read_text().replace(", 'no-show'", ""))
        db.execute("INSERT INTO services VALUES ('S1', 'Cut', 30, 4000)")
        db.execute(
            """INSERT INTO bookings VALUES
               (42, 'Aisha', 'Sam', 'S1', '2026-06-01T09:00', '2026-06-01T09:30',
                'scheduled', NULL, 1)"""
        )
        db.execute("INSERT INTO csv_import VALUES (1)")

    client = create_app(database).test_client()
    assert client.post("/bookings/42/status", data={"status": "no-show"}).status_code == 303
    assert import_csvs(database, tmp_path) == "CSV import already completed."
    with closing(connect(database)) as db:
        row = db.execute("SELECT id, status, price_cents, import_overlap FROM bookings").fetchone()
        assert tuple(row) == (42, "no-show", None, 1)
