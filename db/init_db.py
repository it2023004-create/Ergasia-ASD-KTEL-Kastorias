"""Δημιουργεί τη βάση ktel.db και φορτώνει τα δεδομένα δοκιμής.

Χρήση:  python db/init_db.py
"""
import sqlite3
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB_PATH = HERE / "ktel.db"
TEST_CODES = ("TEST-ACTIVE-1", "TEST-ACTIVE-2", "TEST-CANCELLED")


def next_valid_date(days, start):
    """Πρώτη ημερομηνία από το start στην οποία εκτελείται το δρομολόγιο."""
    for offset in range(7):
        d = start + timedelta(days=offset)
        if str(d.isoweekday()) in days:
            return d


def refresh_test_dates(conn):
    """Βάζει στα εισιτήρια δοκιμής μελλοντικές ημερομηνίες (σήμερα + 7 ημέρες και μετά),
    ώστε να μη λήγουν ποτέ και το DELETE να μην επιστρέφει 409 «έχει αναχωρήσει»."""
    start = date.today() + timedelta(days=7)
    rows = conn.execute(
        "SELECT t.code, d.days FROM tickets t JOIN departures d ON d.id = t.departure_id "
        "WHERE t.code IN (?, ?, ?)", TEST_CODES).fetchall()
    for code, days in rows:
        conn.execute("UPDATE tickets SET travel_date = ? WHERE code = ?",
                     (next_valid_date(days, start).isoformat(), code))


def build(db_path=DB_PATH):
    """Δημιουργεί από την αρχή τη βάση και επιστρέφει πόσες γραμμές έχει κάθε πίνακας."""
    conn = sqlite3.connect(db_path)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript((HERE / "schema.sql").read_text(encoding="utf-8"))
    conn.executescript((HERE / "seed.sql").read_text(encoding="utf-8"))
    refresh_test_dates(conn)
    conn.commit()
    counts = {}
    for table in ("departures", "discounts", "tickets"):
        counts[table] = conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    conn.close()
    return counts


def main():
    for table, n in build().items():
        print(f"{table}: {n} γραμμές")
    print(f"Η βάση δημιουργήθηκε: {DB_PATH}")


if __name__ == "__main__":
    main()