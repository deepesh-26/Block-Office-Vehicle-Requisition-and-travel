"""
Seeds the database with:
  - 6 vehicles (one of them off_road)
  - 10 officers
  - a set of requisitions that deliberately overlap in date/vehicle-type,
    because that is the exact case a paper slip cannot catch.

Run:  python seed.py
"""
import sqlite3
import os
from datetime import date, timedelta

DB_PATH = os.path.join(os.path.dirname(__file__), "block_office.db")
SCHEMA_PATH = os.path.join(os.path.dirname(__file__), "schema.sql")


def today_plus(days):
    return (date.today() + timedelta(days=days)).isoformat()


def seed():
    conn = sqlite3.connect(DB_PATH)
    conn.executescript(open(SCHEMA_PATH).read())

    vehicles = [
        ("TN-01-A-1234", "Jeep", "available"),
        ("TN-01-A-1235", "Jeep", "available"),
        ("TN-01-A-1236", "Car", "available"),
        ("TN-01-A-1237", "Car", "available"),
        ("TN-01-A-1238", "Van", "off_road"),      # deliberately off the road
        ("TN-01-A-1239", "Van", "available"),
    ]
    conn.executemany(
        "INSERT INTO vehicles (reg_no, type, status) VALUES (?, ?, ?)", vehicles
    )

    officers = [
        ("R. Kannan", "Block Development Officer", "Block Office"),
        ("S. Meena", "Panchayat Secretary", "Block Office"),
        ("V. Suresh", "Junior Engineer", "Rural Dev"),
        ("K. Latha", "Health Inspector", "Health Wing"),
        ("M. Prakash", "Agricultural Officer", "Agri Wing"),
        ("P. Deepesh", "Assistant Engineer", "Rural Dev"),
        ("A. Vino", "Accountant", "Block Office"),
        ("N. Revathi", "Welfare Officer", "Welfare Wing"),
        ("T. Ganesh", "Surveyor", "Rural Dev"),
        ("J. Farida", "Clerk", "Block Office"),
    ]
    conn.executemany(
        "INSERT INTO officers (name, designation, block) VALUES (?, ?, ?)", officers
    )

    # Requisitions that overlap in date and vehicle type on purpose.
    # officer_id 1..10 map to the order inserted above.
    d1 = today_plus(2)
    d2 = today_plus(3)
    d3 = today_plus(5)

    requisitions = [
        (1, "Jeep", d1, "District Collectorate", 40),
        (2, "Jeep", d1, "District Collectorate", 42),   # same date, same type as #1 -> only one Jeep can be given
        (3, "Car", d1, "Taluk Office", 15),
        (4, "Van", d1, "PHC Warehouse", 20),             # Van requested same day the only spare Van is off_road-free check
        (5, "Jeep", d2, "Circuit House", 30),
        (6, "Car", d2, "Survey Site", 25),
        (7, "Jeep", d2, "Circuit House", 28),            # overlaps with #5
        (8, "Van", d3, "Relief Camp", 55),
        (9, "Car", d3, "Taluk Office", 18),
        (10, "Jeep", d3, "District Collectorate", 45),
    ]
    conn.executemany(
        """INSERT INTO requisitions
           (officer_id, vehicle_type_wanted, travel_date, destination, expected_distance)
           VALUES (?, ?, ?, ?, ?)""",
        requisitions,
    )

    conn.commit()
    conn.close()
    print(f"Seeded database at {DB_PATH}")
    print(f"Overlapping dates used for demo: {d1} (Jeep x2), {d2} (Jeep x2)")


if __name__ == "__main__":
    seed()
