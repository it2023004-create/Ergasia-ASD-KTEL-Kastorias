"""ΚΤΕΛ Καστοριάς (νέα έκδοση) - Flask backend.

Εκκίνηση:  pip install -r requirements.txt
           python app.py
Αν δεν υπάρχει η βάση, δημιουργείται αυτόματα με τα δεδομένα δοκιμής.
"""
import re
import secrets
import sqlite3
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from flask import Flask, current_app, g, jsonify, request, send_from_directory

BASE_DIR = Path(__file__).resolve().parent
FRONTEND_DIR = BASE_DIR / "frontend"

sys.path.insert(0, str(BASE_DIR / "db"))
import db.init_db as init_db  # noqa: E402

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # χωρίς 0/O και 1/I
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
ATHENS = ZoneInfo("Europe/Athens")


def now_athens():
    return datetime.now(ATHENS).replace(tzinfo=None)


def error(message, status):
    return jsonify({"error": message}), status


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DB_PATH"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")  # απαραίτητο σε ΚΑΘΕ σύνδεση
    return g.db


def parse_date(value):
    """Δέχεται μόνο ΕΕΕΕ-ΜΜ-ΗΗ (με μηδενικά). Επιστρέφει datetime ή None."""
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        return None
    return parsed if parsed.strftime("%Y-%m-%d") == value else None


def departure_datetime(travel_date, time_text):
    return datetime.strptime(f"{travel_date} {time_text}", "%Y-%m-%d %H:%M")


def new_code():
    return "KT-" + "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))


def find_ticket(db, code, email):
    """Βρίσκει εισιτήριο με κωδικό ΚΑΙ email. Λάθος κωδικός ή λάθος email δίνουν το ίδιο αποτέλεσμα (None)."""
    return db.execute(
        """SELECT t.code, t.travel_date, t.passenger_name, t.discount_category, t.status,
                  d.from_stop, d.to_stop, d.time
           FROM tickets t JOIN departures d ON d.id = t.departure_id
           WHERE t.code = ? AND lower(t.email) = ?""",
        (code.strip().upper(), email.strip().lower()),
    ).fetchone()


def create_app(db_path=None):
    # Το static folder είναι ΜΟΝΟ ο φάκελος frontend: ο κώδικας και η βάση δεν σερβίρονται.
    app = Flask(__name__, static_folder=str(FRONTEND_DIR), static_url_path="")
    app.json.ensure_ascii = False
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024
    app.config["DB_PATH"] = Path(db_path) if db_path else init_db.DB_PATH

    if not app.config["DB_PATH"].exists():
        init_db.build(app.config["DB_PATH"])

    @app.teardown_appcontext
    def close_db(_exc):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.get("/")
    def index():
        return send_from_directory(FRONTEND_DIR, "index.html")

    # --- Εργασία 1: εύρεση δρομολογίων -------------------------------------
    @app.get("/api/departures")
    def list_departures():
        db = get_db()
        from_stop = (request.args.get("from") or "").strip()
        to_stop = (request.args.get("to") or "").strip()
        day = (request.args.get("day") or "").strip()

        if not from_stop or not to_stop:
            return error("Συμπληρώστε αφετηρία και προορισμό.", 400)
        stops = {r[0] for r in db.execute(
            "SELECT from_stop FROM departures UNION SELECT to_stop FROM departures")}
        if from_stop not in stops or to_stop not in stops:
            return error("Άγνωστη στάση. Επιλέξτε αφετηρία και προορισμό από τη λίστα.", 400)
        if from_stop == to_stop:
            return error("Η αφετηρία και ο προορισμός πρέπει να είναι διαφορετικά.", 400)

        sql = "SELECT id, from_stop, to_stop, time, days FROM departures WHERE from_stop = ? AND to_stop = ?"
        params = [from_stop, to_stop]
        if day:
            if day not in {"1", "2", "3", "4", "5", "6", "7"}:
                return error("Η ημέρα πρέπει να είναι από 1 (Δευτέρα) έως 7 (Κυριακή).", 400)
            sql += " AND instr(days, ?) > 0"
            params.append(day)
        sql += " ORDER BY time"

        rows = db.execute(sql, params).fetchall()
        return jsonify([
            {"id": r["id"], "from": r["from_stop"], "to": r["to_stop"],
             "time": r["time"], "days": r["days"]} for r in rows
        ])

    # --- Εργασία 2: έκπτωση φοιτητή ----------------------------------------
    @app.get("/api/discounts")
    def list_discounts():
        rows = get_db().execute(
            "SELECT category, percent, conditions FROM discounts ORDER BY percent DESC").fetchall()
        return jsonify([dict(r) for r in rows])

    # --- Υποστηρικτική λειτουργία: δέσμευση εισιτηρίου ---------------------
    @app.post("/api/tickets")
    def create_ticket():
        db = get_db()
        data = request.get_json(silent=True)
        if not isinstance(data, dict):
            return error("Το αίτημα πρέπει να περιέχει έγκυρο JSON.", 400)

        departure_id = data.get("departure_id")
        if isinstance(departure_id, bool) or not isinstance(departure_id, int):
            return error("Μη έγκυρο δρομολόγιο.", 400)

        name = data.get("passenger_name")
        if not isinstance(name, str) or not (1 <= len(name.strip()) <= 100):
            return error("Συμπληρώστε το ονοματεπώνυμο του επιβάτη (έως 100 χαρακτήρες).", 400)
        name = name.strip()

        email = data.get("email")
        if not isinstance(email, str):
            return error("Συμπληρώστε έγκυρο email.", 400)
        email = email.strip().lower()
        if len(email) > 254 or not EMAIL_RE.match(email):
            return error("Συμπληρώστε έγκυρο email.", 400)

        travel_date = data.get("travel_date")
        parsed = parse_date(travel_date)
        if parsed is None:
            return error("Η ημερομηνία πρέπει να έχει τη μορφή ΕΕΕΕ-ΜΜ-ΗΗ.", 400)

        discount = data.get("discount_category")
        if discount in (None, ""):
            discount = None
        elif not isinstance(discount, str):
            return error("Μη έγκυρη κατηγορία έκπτωσης.", 400)

        departure = db.execute(
            "SELECT id, time, days FROM departures WHERE id = ?", (departure_id,)).fetchone()
        if departure is None:
            return error("Το δρομολόγιο δεν υπάρχει.", 404)
        if str(parsed.isoweekday()) not in departure["days"]:
            return error("Το δρομολόγιο δεν εκτελείται την ημέρα που επιλέξατε.", 400)
        if departure_datetime(travel_date, departure["time"]) <= now_athens():
            return error("Το δρομολόγιο έχει ήδη αναχωρήσει. Επιλέξτε μελλοντική ημερομηνία.", 400)
        if discount is not None and db.execute(
                "SELECT 1 FROM discounts WHERE category = ?", (discount,)).fetchone() is None:
            return error("Η κατηγορία έκπτωσης δεν υπάρχει.", 400)

        for _ in range(5):
            code = new_code()
            try:
                db.execute(
                    "INSERT INTO tickets (code, departure_id, travel_date, passenger_name, email, discount_category) "
                    "VALUES (?, ?, ?, ?, ?, ?)",
                    (code, departure_id, travel_date, name, email, discount))
                db.commit()
                return jsonify({"code": code, "status": "active"}), 201
            except sqlite3.IntegrityError:
                db.rollback()  # σύγκρουση κωδικού: δοκιμάζουμε νέο
        return error("Δεν ήταν δυνατή η δημιουργία του εισιτηρίου. Δοκιμάστε ξανά.", 500)

    # --- Εργασία 3 (α): εμφάνιση εισιτηρίου πριν την ακύρωση ---------------
    @app.get("/api/tickets/<code>")
    def get_ticket(code):
        email = (request.args.get("email") or "").strip()
        if not email:
            return error("Συμπληρώστε το email του εισιτηρίου.", 400)
        ticket = find_ticket(get_db(), code, email)
        if ticket is None:
            return error("Δεν βρέθηκε εισιτήριο με αυτά τα στοιχεία.", 404)
        return jsonify({
            "code": ticket["code"], "from": ticket["from_stop"], "to": ticket["to_stop"],
            "travel_date": ticket["travel_date"], "time": ticket["time"],
            "passenger_name": ticket["passenger_name"],
            "discount_category": ticket["discount_category"], "status": ticket["status"],
        })

    # --- Εργασία 3 (β): ακύρωση εισιτηρίου (soft delete) --------------------
    @app.delete("/api/tickets/<code>")
    def cancel_ticket(code):
        db = get_db()
        email = (request.args.get("email") or "").strip()
        if not email:
            return error("Συμπληρώστε το email του εισιτηρίου.", 400)
        ticket = find_ticket(db, code, email)
        if ticket is None:
            return error("Δεν βρέθηκε εισιτήριο με αυτά τα στοιχεία.", 404)
        if ticket["status"] == "cancelled":
            return error("Το εισιτήριο έχει ήδη ακυρωθεί.", 409)
        if departure_datetime(ticket["travel_date"], ticket["time"]) <= now_athens():
            return error("Το δρομολόγιο έχει ήδη αναχωρήσει. Η ακύρωση δεν είναι δυνατή.", 409)

        # Δεν σβήνουμε τη γραμμή: αλλάζουμε μόνο την κατάσταση (soft delete)
        cur = db.execute(
            "UPDATE tickets SET status = 'cancelled' WHERE code = ? AND status = 'active'",
            (ticket["code"],))
        db.commit()
        if cur.rowcount != 1:
            return error("Το εισιτήριο έχει ήδη ακυρωθεί.", 409)
        return jsonify({"code": ticket["code"], "status": "cancelled"})

    # --- Σφάλματα πάντα σε JSON ---------------------------------------------
    @app.errorhandler(404)
    def not_found(_e):
        return error("Η σελίδα δεν βρέθηκε.", 404)

    @app.errorhandler(405)
    def method_not_allowed(_e):
        return error("Η μέθοδος δεν επιτρέπεται για αυτή τη διαδρομή.", 405)

    @app.errorhandler(413)
    def too_large(_e):
        return error("Το αίτημα είναι πολύ μεγάλο.", 413)

    @app.errorhandler(500)
    def server_error(_e):
        return error("Παρουσιάστηκε εσωτερικό σφάλμα. Δοκιμάστε ξανά.", 500)

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000)