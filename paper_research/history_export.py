from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any
from typing import Any


def _parse_message_data(raw_message_data: str) -> Any:
    try:
        return json.loads(raw_message_data)
    except json.JSONDecodeError:
        return raw_message_data


def export_history_sqlite_to_json(sqlite_path: Path, output_path: Path) -> None:
    if not sqlite_path.exists():
        return

    output_path.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(str(sqlite_path)) as conn:
        conn.row_factory = sqlite3.Row
        sessions = [
            {
                "session_id": row["session_id"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
            }
            for row in conn.execute(
                """
                SELECT session_id, created_at, updated_at
                FROM agent_sessions
                ORDER BY created_at ASC, session_id ASC
                """
            ).fetchall()
        ]

        messages = [
            {
                "id": row["id"],
                "session_id": row["session_id"],
                "created_at": row["created_at"],
                "raw_message_data": row["message_data"],
                "message": _parse_message_data(row["message_data"]),
            }
            for row in conn.execute(
                """
                SELECT id, session_id, message_data, created_at
                FROM agent_messages
                ORDER BY id ASC
                """
            ).fetchall()
        ]

    history = {
        "sqlite_path": str(sqlite_path),
        "session_count": len(sessions),
        "message_count": len(messages),
        "sessions": sessions,
        "messages": messages,
    }
    output_path.write_text(json.dumps(history, indent=2, sort_keys=True), encoding="utf-8")


def export_history_json_for_context(context: Any) -> None:
    sqlite_path = getattr(context, "history_db_path", None)
    if sqlite_path is None:
        return
    if str(sqlite_path) == ":memory:":
        return
    export_history_sqlite_to_json(sqlite_path, sqlite_path.with_suffix(".json"))
