"""
Block Office Vehicle Requisition and Trip Approval System
Backend: Flask + SQLite

Run:
    python seed.py        # once, to (re)create and populate the database
    python app.py          # starts the server on http://127.0.0.1:5000
"""
import os
import sqlite3
from datetime import date, datetime, timedelta

from flask import Flask, g, jsonify, request, send_from_directory

BASE_DIR = os.path.dirname(__file__)
DB_PATH = os.path.join(BASE_DIR, "block_office.db")
FRONTEND_DIR = os.path.join(os.path.dirname(BASE_DIR), "frontend")

app = Flask(__name__, static_folder=FRONTEND_DIR, static_url_path="")


@app.errorhandler(sqlite3.OperationalError)
def handle_db_unavailable(e):
    # Task 5: the database being briefly unreachable (locked, busy, etc.)
    # must surface as a clean error, not a stack trace. This catches it
    # wherever it happens in a request, not just inside one endpoint.
    return jsonify({
        "error": "database_unavailable",
        "details": [f"Could not reach the database, please retry: {e}"],
    }), 503


# ---------------------------------------------------------------- DB helpers
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH, timeout=3)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def row_to_dict(row):
    return dict(row) if row else None


def rows_to_list(rows):
    return [dict(r) for r in rows]


def is_valid_date(value):
    try:
        datetime.strptime(value, "%Y-%m-%d")
        return True
    except (ValueError, TypeError):
        return False


# ---------------------------------------------------------------- Frontend
@app.route("/")
def index():
    return send_from_directory(FRONTEND_DIR, "index.html")


@app.route("/<path:path>")
def static_files(path):
    return send_from_directory(FRONTEND_DIR, path)


# ---------------------------------------------------------------- Officers
@app.route("/api/officers", methods=["GET"])
def list_officers():
    db = get_db()
    rows = db.execute("SELECT * FROM officers ORDER BY name").fetchall()
    return jsonify(rows_to_list(rows))


# ---------------------------------------------------------------- Vehicles
@app.route("/api/vehicles", methods=["GET"])
def list_vehicles():
    db = get_db()
    rows = db.execute("SELECT * FROM vehicles ORDER BY reg_no").fetchall()
    return jsonify(rows_to_list(rows))


@app.route("/api/vehicles/<int:vehicle_id>/commitments", methods=["GET"])
def vehicle_commitments(vehicle_id):
    """Everything this vehicle is committed to in the coming 7 days."""
    db = get_db()
    today = date.today().isoformat()
    week_ahead = (date.today() + timedelta(days=7)).isoformat()
    rows = db.execute(
        """
        SELECT a.travel_date, r.id AS requisition_id, r.destination,
               r.status, o.name AS officer_name
        FROM allotments a
        JOIN requisitions r ON r.id = a.requisition_id
        JOIN officers o ON o.id = r.officer_id
        WHERE a.vehicle_id = ?
          AND a.travel_date BETWEEN ? AND ?
          AND r.status IN ('approved', 'closed')
        ORDER BY a.travel_date
        """,
        (vehicle_id, today, week_ahead),
    ).fetchall()
    return jsonify(rows_to_list(rows))


@app.route("/api/vehicles/<int:vehicle_id>/monthly-distance", methods=["GET"])
def vehicle_monthly_distance(vehicle_id):
    """Distance run this month, derived from closed trips (never hand-entered)."""
    db = get_db()
    month_start = date.today().replace(day=1).isoformat()
    row = db.execute(
        """
        SELECT COALESCE(SUM(t.distance_run), 0) AS total_distance,
               COUNT(t.id) AS trip_count
        FROM trips t
        JOIN requisitions r ON r.id = t.requisition_id
        JOIN allotments a ON a.requisition_id = r.id
        WHERE a.vehicle_id = ?
          AND t.closed_at >= ?
        """,
        (vehicle_id, month_start),
    ).fetchone()
    return jsonify(row_to_dict(row))


@app.route("/api/vehicles/overview", methods=["GET"])
def vehicles_overview():
    """One view: every vehicle, its status, what it's committed to next week,
    and what it has run this month. This is Task 4's vehicle view."""
    db = get_db()
    vehicles = db.execute("SELECT * FROM vehicles ORDER BY reg_no").fetchall()
    today = date.today().isoformat()
    week_ahead = (date.today() + timedelta(days=7)).isoformat()
    month_start = date.today().replace(day=1).isoformat()

    result = []
    for v in vehicles:
        commitments = db.execute(
            """
            SELECT a.travel_date, r.destination, o.name AS officer_name
            FROM allotments a
            JOIN requisitions r ON r.id = a.requisition_id
            JOIN officers o ON o.id = r.officer_id
            WHERE a.vehicle_id = ? AND a.travel_date BETWEEN ? AND ?
              AND r.status IN ('approved', 'closed')
            ORDER BY a.travel_date
            """,
            (v["id"], today, week_ahead),
        ).fetchall()
        distance_row = db.execute(
            """
            SELECT COALESCE(SUM(t.distance_run), 0) AS total_distance
            FROM trips t
            JOIN requisitions r ON r.id = t.requisition_id
            JOIN allotments a ON a.requisition_id = r.id
            WHERE a.vehicle_id = ? AND t.closed_at >= ?
            """,
            (v["id"], month_start),
        ).fetchone()
        result.append(
            {
                **row_to_dict(v),
                "upcoming_commitments": rows_to_list(commitments),
                "distance_this_month": distance_row["total_distance"],
            }
        )
    return jsonify(result)


# ---------------------------------------------------------------- Requisitions
@app.route("/api/requisitions", methods=["GET"])
def list_requisitions():
    db = get_db()
    status = request.args.get("status")
    query = """
        SELECT r.*, o.name AS officer_name,
               a.vehicle_id AS allotted_vehicle_id, v.reg_no AS allotted_vehicle_reg
        FROM requisitions r
        JOIN officers o ON o.id = r.officer_id
        LEFT JOIN allotments a ON a.requisition_id = r.id
        LEFT JOIN vehicles v ON v.id = a.vehicle_id
    """
    params = ()
    if status:
        query += " WHERE r.status = ?"
        params = (status,)
    query += " ORDER BY r.travel_date, r.id"
    rows = db.execute(query, params).fetchall()
    return jsonify(rows_to_list(rows))


@app.route("/api/requisitions", methods=["POST"])
def create_requisition():
    """Task 2: raise a requisition. All validation happens here (server side),
    never trusting whatever the browser already checked."""
    data = request.get_json(silent=True) or {}

    officer_id = data.get("officer_id")
    vehicle_type_wanted = (data.get("vehicle_type_wanted") or "").strip()
    travel_date = (data.get("travel_date") or "").strip()
    destination = (data.get("destination") or "").strip()
    expected_distance = data.get("expected_distance")

    errors = []
    if not officer_id:
        errors.append("officer_id is required.")
    if not vehicle_type_wanted:
        errors.append("vehicle_type_wanted is required.")
    if not destination:
        errors.append("destination is required.")
    if not is_valid_date(travel_date):
        errors.append("travel_date must be a valid date in YYYY-MM-DD format.")
    elif travel_date < date.today().isoformat():
        errors.append(f"Cannot raise a requisition for {travel_date}: that date has already passed.")

    if expected_distance is not None:
        try:
            expected_distance = float(expected_distance)
            if expected_distance < 0:
                errors.append("expected_distance cannot be negative.")
        except (TypeError, ValueError):
            errors.append("expected_distance must be a number.")

    if errors:
        return jsonify({"error": "validation_failed", "details": errors}), 400

    db = get_db()
    officer = db.execute("SELECT id FROM officers WHERE id = ?", (officer_id,)).fetchone()
    if not officer:
        return jsonify({"error": "validation_failed", "details": [f"No officer with id {officer_id}."]}), 400

    cur = db.execute(
        """INSERT INTO requisitions
           (officer_id, vehicle_type_wanted, travel_date, destination, expected_distance)
           VALUES (?, ?, ?, ?, ?)""",
        (officer_id, vehicle_type_wanted, travel_date, destination, expected_distance),
    )
    db.commit()
    new_row = db.execute("SELECT * FROM requisitions WHERE id = ?", (cur.lastrowid,)).fetchone()
    return jsonify(row_to_dict(new_row)), 201


@app.route("/api/requisitions/<int:req_id>/available-vehicles", methods=["GET"])
def available_vehicles_for_requisition(req_id):
    """Vehicles of the requested type that are not off the road and not
    already allotted to someone else on that date."""
    db = get_db()
    req = db.execute("SELECT * FROM requisitions WHERE id = ?", (req_id,)).fetchone()
    if not req:
        return jsonify({"error": "not_found", "details": [f"No requisition with id {req_id}."]}), 404

    rows = db.execute(
        """
        SELECT v.* FROM vehicles v
        WHERE v.type = ?
          AND v.status = 'available'
          AND v.id NOT IN (
              SELECT vehicle_id FROM allotments WHERE travel_date = ?
          )
        ORDER BY v.reg_no
        """,
        (req["vehicle_type_wanted"], req["travel_date"]),
    ).fetchall()
    return jsonify(rows_to_list(rows))


@app.route("/api/requisitions/<int:req_id>/approve", methods=["POST"])
def approve_requisition(req_id):
    """Task 3 & 5: approve a requisition against a specific vehicle.

    Checking availability and writing the allotment happen in one atomic
    database transaction. The UNIQUE(vehicle_id, travel_date) constraint on
    the allotments table is the real guarantee: even if two requests read
    "available" at the same instant, only one INSERT can succeed. The loser
    gets a 409 and the requisition it was trying to approve stays pending,
    ready to be approved again against a different vehicle.
    """
    data = request.get_json(silent=True) or {}
    vehicle_id = data.get("vehicle_id")
    if not vehicle_id:
        return jsonify({"error": "validation_failed", "details": ["vehicle_id is required."]}), 400

    db = get_db()
    req = db.execute("SELECT * FROM requisitions WHERE id = ?", (req_id,)).fetchone()
    if not req:
        return jsonify({"error": "not_found", "details": [f"No requisition with id {req_id}."]}), 404
    if req["status"] != "pending":
        return jsonify({
            "error": "invalid_state",
            "details": [f"Requisition {req_id} is '{req['status']}', not 'pending'; nothing to approve."]
        }), 409

    vehicle = db.execute("SELECT * FROM vehicles WHERE id = ?", (vehicle_id,)).fetchone()
    if not vehicle:
        return jsonify({"error": "not_found", "details": [f"No vehicle with id {vehicle_id}."]}), 404
    if vehicle["status"] == "off_road":
        return jsonify({
            "error": "vehicle_unavailable",
            "details": [f"Vehicle {vehicle['reg_no']} is off the road and cannot be allotted."]
        }), 409

    try:
        db.execute("BEGIN IMMEDIATE")
        # Insert the allotment first. UNIQUE(vehicle_id, travel_date) is the
        # gate: if another transaction has already allotted this vehicle for
        # this date, this INSERT raises IntegrityError and nothing is
        # written. This closes the exact race window a plain
        # "check-then-write" would leave open.
        db.execute(
            "INSERT INTO allotments (requisition_id, vehicle_id, travel_date) VALUES (?, ?, ?)",
            (req_id, vehicle_id, req["travel_date"]),
        )
        db.execute(
            "UPDATE requisitions SET status = 'approved' WHERE id = ? AND status = 'pending'",
            (req_id,),
        )
        db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        return jsonify({
            "error": "vehicle_already_allotted",
            "details": [
                f"Vehicle {vehicle['reg_no']} was allotted to another requisition for "
                f"{req['travel_date']} a moment ago. Choose a different vehicle."
            ],
        }), 409
    except sqlite3.OperationalError as e:
        db.rollback()
        return jsonify({
            "error": "database_unavailable",
            "details": [f"Could not reach the database, please retry: {e}"],
        }), 503

    updated = db.execute(
        """
        SELECT r.*, a.vehicle_id AS allotted_vehicle_id, v.reg_no AS allotted_vehicle_reg
        FROM requisitions r
        JOIN allotments a ON a.requisition_id = r.id
        JOIN vehicles v ON v.id = a.vehicle_id
        WHERE r.id = ?
        """,
        (req_id,),
    ).fetchone()
    return jsonify(row_to_dict(updated)), 200


@app.route("/api/requisitions/<int:req_id>/reject", methods=["POST"])
def reject_requisition(req_id):
    db = get_db()
    req = db.execute("SELECT * FROM requisitions WHERE id = ?", (req_id,)).fetchone()
    if not req:
        return jsonify({"error": "not_found", "details": [f"No requisition with id {req_id}."]}), 404
    if req["status"] != "pending":
        return jsonify({
            "error": "invalid_state",
            "details": [f"Requisition {req_id} is '{req['status']}', not 'pending'."]
        }), 409
    db.execute("UPDATE requisitions SET status = 'rejected' WHERE id = ?", (req_id,))
    db.commit()
    updated = db.execute("SELECT * FROM requisitions WHERE id = ?", (req_id,)).fetchone()
    return jsonify(row_to_dict(updated)), 200


@app.route("/api/requisitions/<int:req_id>/close-trip", methods=["POST"])
def close_trip(req_id):
    """Task 4: close a trip with opening/closing odometer readings.
    Distance is always derived from the readings, never accepted as a typed figure."""
    data = request.get_json(silent=True) or {}
    opening = data.get("opening_odometer")
    closing = data.get("closing_odometer")

    errors = []
    try:
        opening = float(opening)
    except (TypeError, ValueError):
        errors.append("opening_odometer must be a number.")
    try:
        closing = float(closing)
    except (TypeError, ValueError):
        errors.append("closing_odometer must be a number.")
    if errors:
        return jsonify({"error": "validation_failed", "details": errors}), 400

    db = get_db()
    req = db.execute("SELECT * FROM requisitions WHERE id = ?", (req_id,)).fetchone()
    if not req:
        return jsonify({"error": "not_found", "details": [f"No requisition with id {req_id}."]}), 404
    if req["status"] != "approved":
        return jsonify({
            "error": "invalid_state",
            "details": [f"Requisition {req_id} is '{req['status']}'; only an 'approved' trip can be closed."]
        }), 409

    # Task 5: a closing reading below the opening one is a data-entry error.
    # Refuse it outright rather than silently recording a negative distance.
    if closing < opening:
        return jsonify({
            "error": "validation_failed",
            "details": [
                f"Closing odometer ({closing}) is lower than opening odometer ({opening}). "
                "This is a data-entry error and the trip has not been closed."
            ],
        }), 400

    distance_run = round(closing - opening, 2)

    try:
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            """INSERT INTO trips (requisition_id, opening_odometer, closing_odometer, distance_run)
               VALUES (?, ?, ?, ?)""",
            (req_id, opening, closing, distance_run),
        )
        db.execute("UPDATE requisitions SET status = 'closed' WHERE id = ?", (req_id,))
        db.commit()
    except sqlite3.OperationalError as e:
        db.rollback()
        return jsonify({
            "error": "database_unavailable",
            "details": [f"Could not reach the database, please retry: {e}"],
        }), 503

    trip = db.execute("SELECT * FROM trips WHERE requisition_id = ?", (req_id,)).fetchone()
    return jsonify(row_to_dict(trip)), 200


if __name__ == "__main__":
    if not os.path.exists(DB_PATH):
        print("No database found. Run 'python seed.py' first.")
    app.run(debug=True, port=5000)
