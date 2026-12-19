-- Σχήμα βάσης: ΚΤΕΛ Καστοριάς (νέα έκδοση)
-- Σχέσεις: tickets.departure_id -> departures.id
--          tickets.discount_category -> discounts.category

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS tickets;
DROP TABLE IF EXISTS discounts;
DROP TABLE IF EXISTS departures;

CREATE TABLE departures (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    from_stop   TEXT NOT NULL CHECK (length(trim(from_stop)) > 0),
    to_stop     TEXT NOT NULL CHECK (length(trim(to_stop)) > 0),
    time        TEXT NOT NULL CHECK (time GLOB '[0-2][0-9]:[0-5][0-9]'),
    -- ημέρες εκτέλεσης ως ψηφία: 1=Δευτέρα ... 7=Κυριακή (π.χ. '12345')
    days        TEXT NOT NULL CHECK (length(days) BETWEEN 1 AND 7 AND days NOT GLOB '*[^1-7]*'),
    UNIQUE (from_stop, to_stop, time, days)
);

CREATE TABLE discounts (
    category    TEXT PRIMARY KEY,
    percent     INTEGER NOT NULL CHECK (percent BETWEEN 0 AND 100),
    conditions  TEXT NOT NULL
);

CREATE TABLE tickets (
    code               TEXT PRIMARY KEY,
    departure_id       INTEGER NOT NULL REFERENCES departures(id),
    travel_date        TEXT NOT NULL CHECK (travel_date GLOB '[0-9][0-9][0-9][0-9]-[0-1][0-9]-[0-3][0-9]'),
    passenger_name     TEXT NOT NULL CHECK (length(trim(passenger_name)) > 0),
    email              TEXT NOT NULL CHECK (email LIKE '%_@_%._%'),
    discount_category  TEXT REFERENCES discounts(category),
    status             TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active', 'cancelled')),
    created_at         TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX idx_tickets_departure ON tickets(departure_id);