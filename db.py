"""SQLite storage with FTS5 full-text search. Zero cost, zero config."""
from __future__ import annotations

from typing import Optional

import json
import os
import sqlite3
import time

DB_PATH = os.environ.get("SCREENSHOT_DB", os.path.join(os.path.dirname(__file__), "screenshots.db"))


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _conn() as c:
        c.execute("""
            CREATE TABLE IF NOT EXISTS items (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                captured_at TEXT,
                received_at REAL,
                source_app TEXT,
                image_path TEXT,
                category TEXT,
                summary TEXT,
                full_text TEXT,
                entities TEXT,
                tags TEXT,
                action_items TEXT,
                provider TEXT,
                synced INTEGER DEFAULT 0
            )""")
        c.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS items_fts USING fts5(
                summary, full_text, tags, category,
                content='items', content_rowid='id')""")
        c.execute("""
            CREATE TRIGGER IF NOT EXISTS items_ai AFTER INSERT ON items BEGIN
                INSERT INTO items_fts(rowid, summary, full_text, tags, category)
                VALUES (new.id, new.summary, new.full_text, new.tags, new.category);
            END""")


def add_item(captured_at: str, source_app: str, image_path: str, record: dict) -> int:
    with _conn() as c:
        cur = c.execute(
            """INSERT INTO items (captured_at, received_at, source_app, image_path,
               category, summary, full_text, entities, tags, action_items, provider)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (captured_at, time.time(), source_app, image_path,
             record["category"], record["summary"], record["full_text"],
             json.dumps(record["entities"]), " ".join(record["tags"]),
             json.dumps(record["action_items"]), record["provider"]))
        return cur.lastrowid


def mark_synced(item_id: int) -> None:
    with _conn() as c:
        c.execute("UPDATE items SET synced=1 WHERE id=?", (item_id,))


def _row_to_dict(r: sqlite3.Row) -> dict:
    d = dict(r)
    d["entities"] = json.loads(d["entities"] or "{}")
    d["action_items"] = json.loads(d["action_items"] or "[]")
    d["tags"] = (d["tags"] or "").split()
    return d


def search(query: str, category: Optional[str] = None, limit: int = 50) -> list[dict]:
    with _conn() as c:
        if query.strip():
            # Quote each term so user input can't break FTS5 syntax.
            fts_q = " ".join(f'"{t}"' for t in query.split())
            sql = """SELECT i.* FROM items i JOIN items_fts f ON f.rowid = i.id
                     WHERE items_fts MATCH ?"""
            params: list = [fts_q]
        else:
            sql = "SELECT * FROM items WHERE 1=1"
            params = []
        if category:
            sql += " AND i.category = ?" if query.strip() else " AND category = ?"
            params.append(category)
        sql += " ORDER BY i.id DESC LIMIT ?" if query.strip() else " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        return [_row_to_dict(r) for r in c.execute(sql, params).fetchall()]


def recent(limit: int = 50) -> list[dict]:
    return search("", limit=limit)


def get_item(item_id: int) -> Optional[dict]:
    with _conn() as c:
        row = c.execute("SELECT * FROM items WHERE id=?", (item_id,)).fetchone()
        return _row_to_dict(row) if row else None


def category_counts() -> dict:
    with _conn() as c:
        rows = c.execute(
            "SELECT category, COUNT(*) n FROM items GROUP BY category ORDER BY n DESC"
        ).fetchall()
        return {r["category"]: r["n"] for r in rows}
