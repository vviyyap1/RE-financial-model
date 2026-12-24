"""Chats, messages and app settings in SQLite.

A message holds a list of blocks:
  {"type": "text", "text": ...}
  {"type": "tool", "id": ..., "name": ..., "input": {...}, "result": str | None, "is_error": bool}
  {"type": "error", "text": ...}
"""

import json
import sqlite3
import threading
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS chats (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    session_id TEXT,
    skills TEXT NOT NULL DEFAULT '[]',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    chat_id TEXT NOT NULL REFERENCES chats(id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    blocks TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS messages_by_chat ON messages(chat_id, id);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _chat(row: sqlite3.Row) -> dict[str, Any]:
    return {**dict(row), "skills": json.loads(row["skills"])}


class Store:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path, check_same_thread=False)
        self._db.row_factory = sqlite3.Row
        self._db.execute("PRAGMA foreign_keys = ON")
        self._db.executescript(SCHEMA)
        self._lock = threading.Lock()

    def _write(self, sql: str, args: tuple = ()) -> sqlite3.Cursor:
        with self._lock, self._db:
            return self._db.execute(sql, args)

    def _read(self, sql: str, args: tuple = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def get_setting(self, key: str, default: Any) -> Any:
        rows = self._read("SELECT value FROM settings WHERE key = ?", (key,))
        return json.loads(rows[0]["value"]) if rows else default

    def set_setting(self, key: str, value: Any) -> None:
        self._write("INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)", (key, json.dumps(value)))

    def create_chat(self, title: str, skills: list[str]) -> dict[str, Any]:
        chat_id, now = uuid.uuid4().hex, _now()
        self._write(
            "INSERT INTO chats (id, title, skills, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (chat_id, title, json.dumps(skills), now, now),
        )
        chat = self.get_chat(chat_id)
        assert chat
        return chat

    def list_chats(self) -> list[dict[str, Any]]:
        return [_chat(r) for r in self._read("SELECT * FROM chats ORDER BY updated_at DESC")]

    def get_chat(self, chat_id: str) -> dict[str, Any] | None:
        rows = self._read("SELECT * FROM chats WHERE id = ?", (chat_id,))
        return _chat(rows[0]) if rows else None

    def set_title(self, chat_id: str, title: str) -> None:
        self._write("UPDATE chats SET title = ? WHERE id = ?", (title, chat_id))

    def set_skills(self, chat_id: str, skills: list[str]) -> None:
        self._write("UPDATE chats SET skills = ? WHERE id = ?", (json.dumps(skills), chat_id))

    def set_session(self, chat_id: str, session_id: str) -> None:
        self._write("UPDATE chats SET session_id = ? WHERE id = ?", (session_id, chat_id))

    def delete_chat(self, chat_id: str) -> None:
        self._write("DELETE FROM chats WHERE id = ?", (chat_id,))

    def remove_skill_everywhere(self, slug: str) -> None:
        for chat in self.list_chats():
            if slug in chat["skills"]:
                self.set_skills(chat["id"], [s for s in chat["skills"] if s != slug])

    def add_message(self, chat_id: str, role: str, blocks: list[dict[str, Any]]) -> int:
        now = _now()
        cursor = self._write(
            "INSERT INTO messages (chat_id, role, blocks, created_at) VALUES (?, ?, ?, ?)",
            (chat_id, role, json.dumps(blocks), now),
        )
        self._write("UPDATE chats SET updated_at = ? WHERE id = ?", (now, chat_id))
        assert cursor.lastrowid is not None
        return cursor.lastrowid

    def update_message(self, message_id: int, blocks: list[dict[str, Any]]) -> None:
        self._write("UPDATE messages SET blocks = ? WHERE id = ?", (json.dumps(blocks), message_id))

    def list_messages(self, chat_id: str) -> list[dict[str, Any]]:
        rows = self._read("SELECT id, role, blocks, created_at FROM messages WHERE chat_id = ? ORDER BY id", (chat_id,))
        return [{**dict(r), "blocks": json.loads(r["blocks"])} for r in rows]
