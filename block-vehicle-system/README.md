# Block Office Vehicle Requisition and Trip Approval System

SIH 2026 — Internal Practical Assessment
**Deepesh P · Reg 411725104012 · PSVPEC · CSE PSVPEC · Year II**

A system that replaces the paper requisition slip and the driver's diary. An
officer raises a requisition, it is approved only against a vehicle that is
genuinely available on that date, the trip is closed with the distance
actually run, and the office can see at any moment which vehicles are
committed, which are off the road, and what each has run this month.

---

## 1. Tech Stack

- **Backend:** Python, Flask, `sqlite3` (standard library — no ORM, so the
  schema and every query are visible and auditable)
- **Frontend:** Plain HTML/CSS/JS (three screens, no build step)
- **Database:** SQLite (`backend/block_office.db`, created by `seed.py`)

Everything used is free and runs entirely on a laptop; nothing is built or
purchased.

---

## 2. How to Run

```bash
cd backend
pip install -r requirements.txt
python seed.py       # creates block_office.db and loads the demo data
python app.py         # starts the server on http://127.0.0.1:5000
```

Open `http://127.0.0.1:5000` in a browser. The three screens are linked in
the top navigation bar:

- **Raise Requisition** (`index.html`) — Task 2
- **Approve Requisitions** (`approve.html`) — Tasks 3 & 4 (trip closure)
- **Vehicle View** (`vehicles.html`) — Task 4

To re-run the double-allotment demo (Task 5):

```bash
# with the server already running against a freshly-seeded database
cd demo
python concurrency_demo.py
```

---

## 3. Schema

### 3.1 Entities

| Entity | Primary Key | Foreign Keys | Purpose |
|---|---|---|---|
| `vehicles` | `id` | — | The physical fleet, and whether each is roadworthy |
| `officers` | `id` | — | Who can raise a requisition |
| `requisitions` | `id` | `officer_id → officers.id` | The request itself: what, when, where |
| `allotments` | `id` | `requisition_id → requisitions.id` (unique), `vehicle_id → vehicles.id` | Which vehicle was actually given to which requisition |
| `trips` | `id` | `requisition_id → requisitions.id` (unique) | The closed-out record of what actually ran |

`allotments` is deliberately a separate table from `requisitions` rather than
a `vehicle_id` column bolted onto it: a requisition can exist, be approved,
and be closed without ever having "just a column" that two writers could
stomp on independently. The allotment is its own row with its own
constraint (see §5).

### 3.2 Entity-Relationship Diagram

```mermaid
erDiagram
    OFFICERS ||--o{ REQUISITIONS : raises
    REQUISITIONS ||--o| ALLOTMENTS : "results in"
    VEHICLES ||--o{ ALLOTMENTS : "is allotted in"
    REQUISITIONS ||--o| TRIPS : "closed as"

    OFFICERS {
        int id PK
        string name
        string designation
        string block
    }
    VEHICLES {
        int id PK
        string reg_no
        string type
        string status "available | off_road"
    }
    REQUISITIONS {
        int id PK
        int officer_id FK
        string vehicle_type_wanted
        string travel_date
        string destination
        real expected_distance
        string status "pending|approved|rejected|closed"
    }
    ALLOTMENTS {
        int id PK
        int requisition_id FK "UNIQUE"
        int vehicle_id FK
        string travel_date
    }
    TRIPS {
        int id PK
        int requisition_id FK "UNIQUE"
        real opening_odometer
        real closing_odometer
        real distance_run
    }
```

Full DDL: [`backend/schema.sql`](backend/schema.sql)

### 3.3 Vehicle States

| State | Meaning |
|---|---|
| `available` | Roadworthy. May still be committed on specific dates via `allotments`; being "available" as a vehicle and being "free on 27 July" are two different questions, both answered by the schema (vehicle status vs. the allotments table). |
| `off_road` | In the workshop / unfit for use. Can never be allotted, on any date, until an admin changes its status back. |

The seed data deliberately puts one van (`TN-01-A-1238`) `off_road` so the
approval endpoint has something to correctly refuse.

### 3.4 Requisition States

```
pending ──approve──> approved ──close-trip──> closed
   │
   └──reject──> rejected
```

- **`pending`** — raised, not yet acted on.
- **`approved`** — a specific vehicle has been allotted (row exists in
  `allotments`); the trip hasn't happened/been recorded yet.
- **`rejected`** — an officer's request was declined; terminal state.
- **`closed`** — the trip has been closed with odometer readings; terminal
  state.

Only a `pending` requisition can be approved or rejected. Only an
`approved` requisition can have its trip closed. The API enforces this
(see §4) — it is not just a UI convention.

---

## 4. Seed Data

`backend/seed.py` loads:

- **6 vehicles** — 2 Jeeps, 2 Cars, 2 Vans, with one Van set `off_road`.
- **10 officers** across the block office and its wings.
- **10 requisitions**, with two pairs deliberately overlapping in date and
  vehicle type:
  - Requisitions #1 and #2: both want a **Jeep** on the **same date**.
  - Requisitions #5 and #7: both want a **Jeep** on a **second, later
    date**.

  This is not an accident. Two officers wanting the same class of vehicle
  on the same morning is exactly the case a signed paper slip cannot see,
  because the slip and the diary never talk to each other. The system is
  built to make that collision visible *before* it happens in the car
  park, at the approval step (§5) — and to make it structurally
  impossible for approval to hand out the same vehicle twice (§6).

---

## 5. API Endpoints

All request/response bodies are JSON. All validation is enforced
server-side — the browser's own checks (`required`, `type="date"`, etc.)
are only for a faster feedback loop and can be bypassed by anyone sending
requests directly, so nothing relies on them.

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/officers` | List officers |
| `GET` | `/api/vehicles` | List vehicles and their status |
| `GET` | `/api/vehicles/overview` | Every vehicle + upcoming week's commitments + this month's distance |
| `GET` | `/api/vehicles/<id>/commitments` | One vehicle's commitments in the next 7 days |
| `GET` | `/api/vehicles/<id>/monthly-distance` | One vehicle's distance run this month |
| `GET` | `/api/requisitions?status=` | List requisitions, optionally filtered by status |
| `POST` | `/api/requisitions` | **Task 2.** Raise a requisition |
| `GET` | `/api/requisitions/<id>/available-vehicles` | Vehicles of the requested type that are not `off_road` and not already allotted for that date |
| `POST` | `/api/requisitions/<id>/approve` | **Task 3.** Approve against a specific vehicle |
| `POST` | `/api/requisitions/<id>/reject` | Reject a pending requisition |
| `POST` | `/api/requisitions/<id>/close-trip` | **Task 4.** Close a trip with odometer readings |

### 5.1 `POST /api/requisitions` — validation

Rejects with `400` and a `details` array of messages if:
- `officer_id`, `vehicle_type_wanted`, `destination`, or a valid
  `travel_date` (`YYYY-MM-DD`) is missing,
- `travel_date` is **before today** — e.g. `{"error": "validation_failed",
  "details": ["Cannot raise a requisition for 2020-01-01: that date has
  already passed."]}`,
- `expected_distance` is present but not a non-negative number,
- `officer_id` doesn't refer to a real officer.

### 5.2 `POST /api/requisitions/<id>/approve` — availability and state

Body: `{"vehicle_id": <int>}`

- `404` if the requisition or vehicle doesn't exist.
- `409` if the requisition is not `pending` (nothing to approve).
- `409` if the vehicle's `status` is `off_road`.
- `409 vehicle_already_allotted` if the vehicle was allotted to someone
  else for that date a moment ago (see §6 — this is the concurrent case).
- **`200`** on success, with the requisition now `approved` and the
  allotment recorded, in the same database transaction. Nothing in the
  system can end up with a written allotment and a requisition still
  sitting `pending` — see §6.

### 5.3 `POST /api/requisitions/<id>/close-trip` — trip closure

Body: `{"opening_odometer": <number>, "closing_odometer": <number>}`

- `409` if the requisition is not `approved`.
- `400` if either reading isn't a number.
- **`400`** if `closing_odometer < opening_odometer` — refused outright as
  a data-entry error, e.g.:
  `{"error": "validation_failed", "details": ["Closing odometer (50.0) is
  lower than opening odometer (100.0). This is a data-entry error and the
  trip has not been closed."]}`
  Silently recording a negative distance would corrupt every monthly
  total that reads from this table afterwards, so it is refused instead.
- **`200`** on success: `distance_run = closing_odometer -
  opening_odometer`, stored in `trips`, and the requisition moves to
  `closed`.

### 5.4 Distance and monthly totals

`distance_run` is **always** `closing_odometer - opening_odometer`,
computed by the server at closure time — never a typed-in figure. The
vehicle view's "distance this month" is `SUM(trips.distance_run)` for all
trips closed this calendar month for that vehicle, joined through
`allotments`. Because it is a live aggregate over `trips`, not a stored
counter, it is always defensible against the fuel bill: every kilometre in
the total traces back to a specific pair of odometer readings on a
specific closed trip.

---

## 6. Preventing Double Allotment (Task 5)

**The mechanism.** The `allotments` table has:

```sql
UNIQUE (vehicle_id, travel_date)
```

The approval endpoint checks that the requested vehicle is not `off_road`
and is not already allotted for that date, then — inside a single
`BEGIN IMMEDIATE` transaction — inserts the allotment row and updates the
requisition's status to `approved`. If a second request for the same
vehicle and date is already mid-flight, its `INSERT` hits the `UNIQUE`
constraint and raises `sqlite3.IntegrityError`. The transaction is rolled
back, the requisition it was trying to approve is left untouched
(`pending`, ready to be offered a different vehicle), and the client gets
back a `409 vehicle_already_allotted`.

This is not a "check, then hope nothing changed before we write" pattern —
a plain `SELECT` to check availability followed by a separate `INSERT`
leaves exactly the gap a second, simultaneous approval can fall into. The
`UNIQUE` constraint is enforced by SQLite itself at write time, so the
race window that a `SELECT`-then-`INSERT` leaves open does not exist here:
whichever `INSERT` reaches the database first wins, and the second one
fails at the database level regardless of how close together they were
sent.

**The demonstration.** `demo/concurrency_demo.py` fires two approval
requests for requisitions #1 and #2 — both raised for a Jeep on the same
date in the seed data — against the *same* vehicle, at the same instant,
from two threads synchronized with a `Barrier`. Real, captured output from
a run against this codebase:

```
Fired 2 concurrent approval requests for vehicle id=1 in 0.016s

--- Requisition #1: HTTP 200 ---
{'allotted_vehicle_id': 1, 'allotted_vehicle_reg': 'TN-01-A-1234', 'created_at': '2026-07-25 07:13:22', 'destination': 'District Collectorate', 'expected_distance': 40.0, 'id': 1, 'officer_id': 1, 'status': 'approved', 'travel_date': '2026-07-27', 'vehicle_type_wanted': 'Jeep'}

--- Requisition #2: HTTP 409 ---
{'details': ['Vehicle TN-01-A-1234 was allotted to another requisition for 2026-07-27 a moment ago. Choose a different vehicle.'], 'error': 'vehicle_already_allotted'}

============================================================
PASS: exactly one requisition succeeded (#1), the other was refused (#2).
============================================================
```

Full captured output: [`demo/concurrency_output.txt`](demo/concurrency_output.txt).
(Which of the two wins is not deterministic — thread scheduling decides —
but exactly one winning and one losing, every time, is exactly what was
tested for and is what the constraint guarantees.)

### 6.1 Other failure handling (also Task 5)

- **Closing odometer below opening odometer:** refused with `400` and a
  clear message; the trip is not closed and no distance is recorded.
  Verified: posting `{"opening_odometer": 100, "closing_odometer": 50}`
  returns
  `{"error": "validation_failed", "details": ["Closing odometer (50.0) is
  lower than opening odometer (100.0). This is a data-entry error and the
  trip has not been closed."]}`.
- **Database briefly unreachable:** every write path runs inside a
  transaction; if SQLite can't get a lock in time (`sqlite3.
  OperationalError`, e.g. `database is locked`), the app-level error
  handler in `app.py` catches it anywhere in the request and returns
  `503 {"error": "database_unavailable", "details": [...]}` instead of a
  stack trace. Verified by holding an exclusive lock on the database file
  from a second connection and confirming an in-flight approval returns
  `503` rather than hanging indefinitely or crashing.

---

## 7. Project Structure

```
block-vehicle-system/
├── backend/
│   ├── app.py             # Flask app: all API endpoints
│   ├── schema.sql          # DDL for all 5 tables
│   ├── seed.py              # loads 6 vehicles, 10 officers, overlapping requisitions
│   └── requirements.txt
├── frontend/
│   ├── index.html           # Task 2 — raise a requisition
│   ├── approve.html         # Task 3 & 4 — approve + close trips
│   ├── vehicles.html        # Task 4 — vehicle view
│   ├── nav.js
│   └── style.css
├── demo/
│   ├── concurrency_demo.py   # Task 5 — the double-allotment test
│   └── concurrency_output.txt
└── README.md
```

---

## 8. What Is Not Included

This is an Easy-level assessment and intentionally has no login/auth layer
— any officer can raise a requisition and any user of the approval screen
can approve. Screenshots of the running screens and a screen recording of
one requisition followed end-to-end (as asked for in Task 6) are not
included in this generated copy of the project, since capturing a live
browser is a step to be done on the machine actually running the app —
run the three steps in §2, exercise each screen once, and capture those
yourself before pushing to a public GitHub repository. Everything else
Task 6 asks for — schema diagram, states, endpoint documentation, how
distance/monthly totals are calculated, and how double allotment is made
impossible, with the real captured output of the concurrent test — is
written above.
## 9.project video link

link:https://drive.google.com/file/d/10x0fruR9nxh9PoURtB-VOlDmxh0q44OM/view?usp=sharing