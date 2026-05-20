from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from paper_research.web_api import (
    SESSION_STORAGE_DIR,
    WebSettings,
    delete_session,
    create_session,
    list_messages,
    rename_session,
    run_chat_message,
)


class WebApiTests(unittest.TestCase):
    def test_create_and_rename_session_persist_metadata(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            storage_dir = Path(tmpdir) / "agent_sessions"
            with patch("paper_research.web_api.SESSION_STORAGE_DIR", storage_dir):
                created = create_session(name="Morning Research")
                self.assertEqual(created.name, "Morning Research")
                meta_path = storage_dir / created.id / "web.json"
                self.assertTrue(meta_path.exists())

                renamed = rename_session(created.id, "Afternoon Research")
                self.assertEqual(renamed.name, "Afternoon Research")
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
                self.assertEqual(meta["name"], "Afternoon Research")

    def test_delete_session_removes_session_directory(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            storage_dir = Path(tmpdir) / "agent_sessions"
            with patch("paper_research.web_api.SESSION_STORAGE_DIR", storage_dir):
                created = create_session(name="To Delete")
                session_dir = storage_dir / created.id
                self.assertTrue(session_dir.exists())
                delete_session(created.id)
                self.assertFalse(session_dir.exists())

    def test_list_messages_filters_to_user_and_assistant_messages(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            storage_dir = Path(tmpdir) / "agent_sessions"
            session_id = "session-test"
            session_dir = storage_dir / session_id
            session_dir.mkdir(parents=True, exist_ok=True)
            (session_dir / "state.json").write_text("{}", encoding="utf-8")
            db_path = session_dir / "history.sqlite"

            with sqlite3.connect(db_path) as conn:
                conn.execute(
                    "CREATE TABLE agent_messages (id INTEGER PRIMARY KEY, session_id TEXT, message_data TEXT, created_at TEXT)"
                )
                conn.execute(
                    "INSERT INTO agent_messages VALUES (?, ?, ?, ?)",
                    (1, session_id, json.dumps({"role": "user", "content": "hello"}), "2026-05-19 10:00:00"),
                )
                conn.execute(
                    "INSERT INTO agent_messages VALUES (?, ?, ?, ?)",
                    (
                        2,
                        session_id,
                        json.dumps({"type": "function_call", "name": "search_arxiv", "arguments": "{}"}),
                        "2026-05-19 10:00:01",
                    ),
                )
                conn.execute(
                    "INSERT INTO agent_messages VALUES (?, ?, ?, ?)",
                    (
                        3,
                        session_id,
                        json.dumps(
                            {
                                "role": "assistant",
                                "type": "message",
                                "content": [{"text": "here is the answer", "annotations": []}],
                            }
                        ),
                        "2026-05-19 10:00:02",
                    ),
                )
                conn.commit()

            with patch("paper_research.web_api.SESSION_STORAGE_DIR", storage_dir):
                messages = list_messages(session_id)

            self.assertEqual([message["role"] for message in messages], ["user", "assistant"])
            self.assertEqual(messages[0]["content"], "hello")
            self.assertEqual(messages[1]["content"], "here is the answer")

    @patch("paper_research.web_api.Runner.run_sync")
    @patch("paper_research.web_api.build_agent")
    @patch("paper_research.web_api._client_from_settings")
    def test_run_chat_message_returns_assistant_output(
        self,
        client_from_settings: MagicMock,
        build_agent_mock: MagicMock,
        run_sync_mock: MagicMock,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            storage_dir = Path(tmpdir) / "agent_sessions"
            session_id = "session-test"
            session_dir = storage_dir / session_id
            session_dir.mkdir(parents=True, exist_ok=True)
            (session_dir / "state.json").write_text("{}", encoding="utf-8")
            db_path = session_dir / "history.sqlite"
            with sqlite3.connect(db_path) as conn:
                conn.execute(
                    "CREATE TABLE agent_messages (id INTEGER PRIMARY KEY, session_id TEXT, message_data TEXT, created_at TEXT)"
                )
                conn.commit()

            client_from_settings.return_value = object()
            build_agent_mock.return_value = object()
            run_sync_mock.return_value = type(
                "Result",
                (),
                {"interruptions": [], "final_output": "Final answer", "to_state": lambda self: None},
            )()

            with patch("paper_research.web_api.SESSION_STORAGE_DIR", storage_dir):
                result = run_chat_message(session_id, "hi", WebSettings(backend="ollama", base_url="http://localhost:11434/v1", model="qwen3.5:2b"))

            self.assertEqual(result["message"], "Final answer")
            self.assertEqual(result["final_output"], "Final answer")
            run_sync_mock.assert_called_once()

    @patch("paper_research.web_api.Runner.run_sync")
    @patch("paper_research.web_api.build_agent")
    @patch("paper_research.web_api._client_from_settings")
    def test_run_chat_message_exports_history_json(
        self,
        client_from_settings: MagicMock,
        build_agent_mock: MagicMock,
        run_sync_mock: MagicMock,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            storage_dir = Path(tmpdir) / "agent_sessions"
            session_id = "session-test"
            session_dir = storage_dir / session_id
            session_dir.mkdir(parents=True, exist_ok=True)
            (session_dir / "state.json").write_text("{}", encoding="utf-8")
            db_path = session_dir / "history.sqlite"
            with sqlite3.connect(db_path) as conn:
                conn.execute(
                    "CREATE TABLE agent_messages (id INTEGER PRIMARY KEY, session_id TEXT, message_data TEXT, created_at TEXT)"
                )
                conn.execute(
                    "INSERT INTO agent_messages VALUES (?, ?, ?, ?)",
                    (1, session_id, json.dumps({"role": "user", "content": "hello"}), "2026-05-19 10:00:00"),
                )
                conn.commit()

            client_from_settings.return_value = object()
            build_agent_mock.return_value = object()
            run_sync_mock.return_value = type(
                "Result",
                (),
                {"interruptions": [], "final_output": "Final answer", "to_state": lambda self: None},
            )()

            with patch("paper_research.web_api.SESSION_STORAGE_DIR", storage_dir):
                run_chat_message(
                    session_id,
                    "hi",
                    WebSettings(backend="ollama", base_url="http://localhost:11434/v1", model="qwen3.5:2b"),
                )

            history_json_path = session_dir / "history.json"
            self.assertTrue(history_json_path.exists())
            history = json.loads(history_json_path.read_text(encoding="utf-8"))
            self.assertEqual(history["sqlite_path"], str(db_path))
            self.assertGreaterEqual(history["message_count"], 1)


if __name__ == "__main__":
    unittest.main()
