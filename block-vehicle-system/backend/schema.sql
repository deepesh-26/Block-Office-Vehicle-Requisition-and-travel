-- Block Office Vehicle Requisition and Trip Approval System
-- SQLite schema

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS trips;
DROP TABLE IF EXISTS allotments;
DROP TABLE IF EXISTS requisitions;
DROP TABLE IF EXISTS vehicles;
DROP TABLE IF EXISTS officers;

-- Entity: VEHICLES
-- status: 'available'  -> roadworthy, may or may not be committed on a given date
--         'off_road'   -> in workshop / unfit, can never be allotted, regardless of date
CREATE TABLE vehicles (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    reg_no      TEXT NOT NULL UNIQUE,
    type        TEXT NOT NULL,                     -- Jeep, Car, Van, ...
    status      TEXT NOT NULL DEFAULT 'available'
                CHECK (status IN ('available', 'off_road'))
);

-- Entity: OFFICERS
CREATE TABLE officers (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    designation TEXT,
    block       TEXT
);

-- Entity: REQUISITIONS
-- status progression: pending -> approved -> closed
--                      pending -> rejected
CREATE TABLE requisitions (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    officer_id          INTEGER NOT NULL,
    vehicle_type_wanted TEXT NOT NULL,
    travel_date         TEXT NOT NULL,               -- YYYY-MM-DD
    destination         TEXT NOT NULL,
    expected_distance   REAL,
    status              TEXT NOT NULL DEFAULT 'pending'
                        CHECK (status IN ('pending', 'approved', 'rejected', 'closed')),
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (officer_id) REFERENCES officers(id)
);

-- Entity: ALLOTMENTS (the join between a requisition and the vehicle actually given to it)
-- The UNIQUE(vehicle_id, travel_date) constraint is the single line of the whole
-- project that makes double allotment of the same vehicle on the same date
-- impossible, even under a race condition. See README "Preventing double allotment".
CREATE TABLE allotments (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    requisition_id  INTEGER NOT NULL UNIQUE,
    vehicle_id      INTEGER NOT NULL,
    travel_date     TEXT NOT NULL,
    allotted_at     TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (requisition_id) REFERENCES requisitions(id),
    FOREIGN KEY (vehicle_id) REFERENCES vehicles(id),
    UNIQUE (vehicle_id, travel_date)
);

-- Entity: TRIPS (closure of an approved requisition)
CREATE TABLE trips (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    requisition_id     INTEGER NOT NULL UNIQUE,
    opening_odometer   REAL NOT NULL,
    closing_odometer   REAL NOT NULL,
    distance_run       REAL NOT NULL,
    closed_at          TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (requisition_id) REFERENCES requisitions(id)
);

CREATE INDEX idx_requisitions_status ON requisitions(status);
CREATE INDEX idx_requisitions_date ON requisitions(travel_date);
CREATE INDEX idx_allotments_vehicle_date ON allotments(vehicle_id, travel_date);
