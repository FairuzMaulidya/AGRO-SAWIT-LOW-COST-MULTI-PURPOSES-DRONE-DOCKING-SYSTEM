
import json
import os
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "inspection_data"
DB_PATH = DATA_DIR / "inspection.db"
IMAGE_DIR = DATA_DIR / "images"


@contextmanager
def get_connection():
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row

    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout=30000")
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def validate_inspection_id(inspection_id):
    if not inspection_id:
        raise ValueError("inspection_id tidak ditemukan")

    try:
        return str(uuid.UUID(str(inspection_id)))
    except (ValueError, TypeError, AttributeError):
        raise ValueError("inspection_id bukan UUID yang valid")


def initialize_database():
    with get_connection() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS inspections (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                inspection_id TEXT NOT NULL UNIQUE,
                timestamp TEXT,
                execution_mode TEXT,
                total_objects_detected INTEGER DEFAULT 0,
                analysis_result TEXT,
                raw_response TEXT,
                image_path TEXT,
                sync_status TEXT NOT NULL DEFAULT 'pending',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)


def save_inspection(payload, image_path=None):
    if not isinstance(payload, dict):
        raise ValueError("Payload inspeksi harus berupa JSON object")

    inspection_id = validate_inspection_id(
        payload.get("inspection_id")
    )

    analysis_result = payload.get("analysis_result", {})

    if not isinstance(analysis_result, dict):
        raise ValueError("analysis_result harus berupa JSON object")

    raw_response = json.dumps(
        payload,
        ensure_ascii=False
    )

    with get_connection() as conn:
        cursor = conn.execute("""
            INSERT OR IGNORE INTO inspections (
                inspection_id,
                timestamp,
                execution_mode,
                total_objects_detected,
                analysis_result,
                raw_response,
                image_path,
                sync_status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'pending')
        """, (
            inspection_id,
            payload.get("timestamp"),
            payload.get("execution_mode"),
            payload.get("total_objects_detected", 0),
            json.dumps(analysis_result, ensure_ascii=False),
            raw_response,
            str(image_path) if image_path else None,
        ))

        return cursor.rowcount == 1


def get_inspection(inspection_id):
    inspection_id = validate_inspection_id(inspection_id)

    with get_connection() as conn:
        row = conn.execute("""
            SELECT *
            FROM inspections
            WHERE inspection_id = ?
        """, (inspection_id,)).fetchone()

        return dict(row) if row else None


def get_all_inspections():
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT *
            FROM inspections
            ORDER BY timestamp DESC, id DESC
        """).fetchall()

        return [dict(row) for row in rows]


def get_pending_inspections():
    with get_connection() as conn:
        rows = conn.execute("""
            SELECT *
            FROM inspections
            WHERE sync_status IN ('pending', 'failed')
            ORDER BY id ASC
        """).fetchall()

        return [dict(row) for row in rows]


def update_sync_status(inspection_id, status):
    inspection_id = validate_inspection_id(inspection_id)

    allowed_statuses = {
        "pending",
        "synced",
        "failed",
    }

    if status not in allowed_statuses:
        raise ValueError("Status sinkronisasi tidak valid")

    with get_connection() as conn:
        cursor = conn.execute("""
            UPDATE inspections
            SET sync_status = ?
            WHERE inspection_id = ?
        """, (status, inspection_id))

        return cursor.rowcount > 0


def save_inspection_image(inspection_id, image_bytes):
    inspection_id = validate_inspection_id(inspection_id)

    if not isinstance(image_bytes, bytes):
        raise ValueError("Image harus berupa bytes")

    if (
        len(image_bytes) < 4
        or not image_bytes.startswith(b"\xff\xd8")
        or not image_bytes.endswith(b"\xff\xd9")
    ):
        raise ValueError("File bukan JPEG yang valid")

    IMAGE_DIR.mkdir(parents=True, exist_ok=True)

    image_path = IMAGE_DIR / f"{inspection_id}.jpg"
    temp_path = IMAGE_DIR / f"{inspection_id}.jpg.tmp"

    try:
        with open(temp_path, "wb") as image_file:
            image_file.write(image_bytes)
            image_file.flush()
            os.fsync(image_file.fileno())

        with get_connection() as conn:
            existing = conn.execute("""
                SELECT id
                FROM inspections
                WHERE inspection_id = ?
            """, (inspection_id,)).fetchone()

            if existing is None:
                raise ValueError(
                    "Record inspeksi belum tersimpan di SQLite"
                )

            os.replace(temp_path, image_path)

            conn.execute("""
                UPDATE inspections
                SET image_path = ?
                WHERE inspection_id = ?
            """, (str(image_path), inspection_id))

        return str(image_path)

    finally:
        if temp_path.exists():
            temp_path.unlink()

