"""Human review queue backed by SQLite (stand-in for PostgreSQL + Alembic, see README TODO)."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = Path(os.environ.get("REVIEW_DB", ROOT / "data" / "reviews.sqlite"))


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS reviews (
            request_id TEXT PRIMARY KEY,
            created_at TEXT NOT NULL,
            essay TEXT NOT NULL,
            result_json TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            human_json TEXT
        )
        """
    )
    return conn


def reset_db(path: Path | None = None) -> None:
    global DB_PATH
    if path is not None:
        DB_PATH = path
    if DB_PATH.exists():
        DB_PATH.unlink()


def save_pending(request_id: str, essay: str, result: dict) -> None:
    with _connect() as conn:
        conn.execute(
            "INSERT OR REPLACE INTO reviews(request_id, created_at, essay, result_json, status) VALUES (?,?,?,?,?)",
            (request_id, datetime.now(timezone.utc).isoformat(), essay, json.dumps(result, ensure_ascii=False), "pending"),
        )


def list_queue(status: str = "pending", limit: int = 50) -> list[dict]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT request_id, created_at, essay, result_json, status FROM reviews WHERE status=? ORDER BY created_at LIMIT ?",
            (status, limit),
        ).fetchall()
    out = []
    for r in rows:
        item = dict(r)
        item["result"] = json.loads(item.pop("result_json"))
        out.append(item)
    return out


def add_review(request_id: str, human: dict) -> bool:
    with _connect() as conn:
        cur = conn.execute(
            "UPDATE reviews SET status='reviewed', human_json=? WHERE request_id=?",
            (json.dumps(human, ensure_ascii=False), request_id),
        )
        return cur.rowcount > 0
