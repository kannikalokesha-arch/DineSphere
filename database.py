import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from uuid import uuid4

DB_PATH = Path(__file__).resolve().parent / "restaurant.db"
TABLE_CAPACITIES = [2, 2, 2, 4, 4, 6]
BOOKING_DURATION_MINUTES = 90


def get_connection():
    connection = sqlite3.connect(DB_PATH, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL;")
    connection.execute("PRAGMA foreign_keys=ON;")
    return connection


def init_db():
    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS reservations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                booking_ref TEXT NOT NULL UNIQUE,
                customer_name TEXT NOT NULL,
                phone TEXT NOT NULL,
                email TEXT,
                special_requests TEXT,
                booking_start TEXT NOT NULL,
                booking_end TEXT NOT NULL,
                guests INTEGER NOT NULL,
                table_number INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'Confirmed',
                created_at TEXT NOT NULL
            )
        """)
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_reservations_time ON reservations(status, booking_start, booking_end);"
        )


def get_available_tables(start_dt, guests):
    end_dt = start_dt + timedelta(minutes=BOOKING_DURATION_MINUTES)
    start_text = start_dt.isoformat(timespec="minutes")
    end_text = end_dt.isoformat(timespec="minutes")
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT table_number
            FROM reservations
            WHERE status = 'Confirmed'
              AND booking_start < ?
              AND booking_end > ?
        """, (end_text, start_text)).fetchall()
        occupied = {row["table_number"] for row in rows}
        return [
            t_num for t_num, cap in enumerate(TABLE_CAPACITIES, start=1)
            if cap >= guests and t_num not in occupied
        ]


def suggest_alternative_slots(start_dt, guests):
    """Smart slot recommender: finds up to 3 nearby available time slots automatically."""
    suggestions = []
    offsets = [-60, -30, 30, 60, 90, 120]
    now = datetime.now()
    for mins in offsets:
        candidate = start_dt + timedelta(minutes=mins)
        if candidate <= now:
            continue
        if get_available_tables(candidate, guests):
            suggestions.append(candidate.strftime("%Y-%m-%d %H:%M"))
        if len(suggestions) >= 3:
            break
    return suggestions


def create_reservation(name, phone, email, start, guests, special_requests=""):
    end = start + timedelta(minutes=BOOKING_DURATION_MINUTES)
    start_text = start.isoformat(timespec="minutes")
    end_text = end.isoformat(timespec="minutes")

    connection = get_connection()
    try:
        connection.execute("BEGIN IMMEDIATE")
        duplicate = connection.execute("""
            SELECT id FROM reservations
            WHERE status = 'Confirmed'
              AND booking_start = ?
              AND phone = ?
            LIMIT 1
        """, (start_text, phone)).fetchone()
        if duplicate:
            connection.rollback()
            return None, "A confirmed reservation already exists for this phone number at that date and time."

        rows = connection.execute("""
            SELECT table_number
            FROM reservations
            WHERE status = 'Confirmed'
              AND booking_start < ?
              AND booking_end > ?
        """, (end_text, start_text)).fetchall()

        occupied_tables = {row["table_number"] for row in rows}
        chosen_table = None
        for table_number, capacity in enumerate(TABLE_CAPACITIES, start=1):
            if capacity >= guests and table_number not in occupied_tables:
                chosen_table = table_number
                break

        if chosen_table is None:
            connection.rollback()
            alternatives = suggest_alternative_slots(start, guests)
            alt_msg = f" Suggested nearby times: {', '.join(alternatives)}." if alternatives else ""
            return None, f"No suitable table is available at that time.{alt_msg}"

        booking_ref = "RR-" + uuid4().hex[:8].upper()
        connection.execute("""
            INSERT INTO reservations
            (booking_ref, customer_name, phone, email, special_requests, booking_start,
             booking_end, guests, table_number, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'Confirmed', datetime('now'))
        """, (booking_ref, name, phone, email, special_requests, start_text, end_text, guests, chosen_table))
        connection.commit()

        reservation = connection.execute(
            "SELECT * FROM reservations WHERE booking_ref = ?", (booking_ref,)
        ).fetchone()
        return dict(reservation), None
    except sqlite3.Error:
        connection.rollback()
        raise
    finally:
        connection.close()


def get_reservations():
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT * FROM reservations
            ORDER BY booking_start DESC, id DESC
        """).fetchall()
        return [dict(row) for row in rows]


def get_reservation(reservation_id):
    with get_connection() as connection:
        row = connection.execute(
            "SELECT * FROM reservations WHERE id = ?", (reservation_id,)
        ).fetchone()
        return dict(row) if row else None


def cancel_reservation(reservation_id):
    with get_connection() as connection:
        connection.execute(
            "UPDATE reservations SET status = 'Cancelled' WHERE id = ?",
            (reservation_id,)
        )


def get_occupancy_insights():
    """Live analytics for the Admin Dashboard & AI Concierge."""
    with get_connection() as connection:
        total_confirmed = connection.execute(
            "SELECT COUNT(*) as cnt, COALESCE(SUM(guests), 0) as total_guests FROM reservations WHERE status='Confirmed'"
        ).fetchone()
        peak_hours = connection.execute("""
            SELECT substr(booking_start, 12, 2) as hour, COUNT(*) as bookings
            FROM reservations
            WHERE status='Confirmed'
            GROUP BY hour
            ORDER BY bookings DESC
            LIMIT 3
        """).fetchall()
        return {
            "confirmed_bookings": total_confirmed["cnt"],
            "total_expected_guests": total_confirmed["total_guests"],
            "peak_hours": [dict(r) for r in peak_hours],
            "total_tables": len(TABLE_CAPACITIES),
            "max_table_capacity": max(TABLE_CAPACITIES),
        }
