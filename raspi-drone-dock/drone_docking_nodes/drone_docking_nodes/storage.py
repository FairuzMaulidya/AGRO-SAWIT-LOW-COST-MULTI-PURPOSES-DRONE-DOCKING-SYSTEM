
import sqlite3
import json

from pathlib import Path
from datetime import datetime, timezone


DB_PATH = (
    Path.home()
    / "ros2_ws"
    / "data"
    / "ros2_dev.db"
)


def initialize_database():

    DB_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    with sqlite3.connect(DB_PATH, timeout=10) as conn:

        conn.execute("PRAGMA journal_mode=WAL")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS received_messages (
                event_id TEXT PRIMARY KEY,
                station_id TEXT NOT NULL,
                module TEXT NOT NULL,
                data TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                received_at TEXT NOT NULL,
                sync_status TEXT DEFAULT 'pending'
            )
        """)

        conn.commit()


def save_message(payload):

    initialize_database()

    received_at = datetime.now(
        timezone.utc
    ).isoformat()

    with sqlite3.connect(DB_PATH, timeout=10) as conn:

        cursor = conn.execute("""
            INSERT OR IGNORE INTO received_messages (
                event_id,
                station_id,
                module,
                data,
                recorded_at,
                received_at,
                sync_status
            )
            VALUES (?, ?, ?, ?, ?, ?, 'pending')
        """, (
            payload["event_id"],
            payload["station_id"],
            payload["module"],
            json.dumps(payload["data"]),
            payload["recorded_at"],
            received_at
        ))

        conn.commit()

        return cursor.rowcount == 1


def get_pending_messages(limit=100):

    initialize_database()

    with sqlite3.connect(DB_PATH, timeout=10) as conn:

        conn.row_factory = sqlite3.Row

        rows = conn.execute("""
            SELECT
                event_id,
                station_id,
                module,
                data,
                recorded_at
            FROM received_messages
            WHERE sync_status = 'pending'
            ORDER BY received_at ASC
            LIMIT ?
        """, (limit,)).fetchall()

        messages = []

        for row in rows:

            messages.append({
                "event_id": row["event_id"],
                "station_id": row["station_id"],
                "module": row["module"],
                "data": json.loads(row["data"]),
                "recorded_at": row["recorded_at"]
            })

        return messages


def mark_message_synced(event_id):

    initialize_database()

    with sqlite3.connect(DB_PATH, timeout=10) as conn:

        cursor = conn.execute("""
            UPDATE received_messages
            SET sync_status = 'synced'
            WHERE event_id = ?
            AND sync_status = 'pending'
        """, (event_id,))

        conn.commit()

        return cursor.rowcount == 1
