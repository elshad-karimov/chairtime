CREATE TABLE IF NOT EXISTS services (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    minutes INTEGER NOT NULL CHECK (minutes > 0),
    price_cents INTEGER
);

CREATE TABLE IF NOT EXISTS bookings (
    id INTEGER PRIMARY KEY,
    stylist TEXT NOT NULL,
    client TEXT NOT NULL,
    service_id TEXT NOT NULL REFERENCES services(id),
    starts_at TEXT NOT NULL,
    ends_at TEXT NOT NULL CHECK (ends_at > starts_at),
    status TEXT NOT NULL CHECK (status IN ('scheduled', 'completed', 'cancelled', 'no-show')),
    price_cents INTEGER,
    import_overlap INTEGER NOT NULL DEFAULT 0
);

CREATE INDEX IF NOT EXISTS bookings_by_stylist ON bookings (stylist, starts_at);
CREATE INDEX IF NOT EXISTS bookings_by_start ON bookings (starts_at);

CREATE TABLE IF NOT EXISTS csv_import (
    id INTEGER PRIMARY KEY CHECK (id = 1)
);
