from __future__ import annotations

import asyncio
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from paper_research.web_api import (
    RunProgressHooks,
    WebAppStore,
    WebSettings,
    _turns_begin_turn,
    _format_json_preview,
    create_session,
    delete_session,
    list_messages,
    read_session_progress,
    rename_session,
    read_settings,
    test_settings_connection,
    run_chat_message,
)


class WebApiTests(unittest.TestCase):
    def test_web_app_store_uses_bundled_web_assets(self) -> None:
        store = WebAppStore()
        self.assertTrue((store.web_dir / "index.html").exists())

    def test_web_settings_loads_legacy_schema(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            storage_dir = Path(tmpdir) / "agent_sessions"
            settings_path = storage_dir / "web_settings.json"
            storage_dir.mkdir(parents=True, exist_ok=True)
            settings_path.write_text(
                json.dumps(
                    {
                        "backend": "ollama",
                        "base_url": "http://localhost:11434/v1",
                        "model": "qwen3.5:2b",
                    }
                ),
                encoding="utf-8",
            )

            with patch("paper_research.web_api.SESSION_STORAGE_DIR", storage_dir):
                settings = WebSettings.load()

            self.assertEqual(settings.backend, "ollama")
            self.assertEqual(settings.ollama_base_url, "http://localhost:11434/v1")
            self.assertEqual(settings.ollama_model, "qwen3.5:2b")
            self.assertEqual(settings.api_key, "")

    def test_web_settings_from_payload_preserves_other_backend(self) -> None:
        current = WebSettings(
            backend="ollama",
            ollama_base_url="http://localhost:11434/v1",
            ollama_model="qwen3.5:2b",
            api_base_url="https://triton.example/v1",
            api_model="api-llama-4-scout",
            api_key="old-key",
        )

        updated = WebSettings.from_payload(
            {
                "backend": "llm_api",
                "base_url": "https://api.example/v1",
                "model": "gpt-4.1",
                "api_key": "new-key",
            },
            current,
        )

        self.assertEqual(updated.backend, "llm_api")
        self.assertEqual(updated.ollama_base_url, current.ollama_base_url)
        self.assertEqual(updated.ollama_model, current.ollama_model)
        self.assertEqual(updated.api_base_url, "https://api.example/v1")
        self.assertEqual(updated.api_model, "gpt-4.1")
        self.assertEqual(updated.api_key, "new-key")

    @patch("paper_research.web_api._available_models", return_value=["gpt-4.1"])
    def test_test_settings_connection_accepts_payload(self, available_models: MagicMock) -> None:
        current = WebSettings(
            backend="ollama",
            ollama_base_url="http://localhost:11434/v1",
            ollama_model="qwen3.5:2b",
            api_base_url="https://triton.example/v1",
            api_model="api-llama-4-scout",
            api_key="old-key",
        )

        result = test_settings_connection(
            current,
            payload={
                "backend": "llm_api",
                "base_url": "https://api.example/v1",
                "model": "gpt-4.1",
                "api_key": "new-key",
            },
        )

        self.assertTrue(result["ok"])
        self.assertEqual(result["backend"], "llm_api")
        self.assertEqual(result["base_url"], "https://api.example/v1")
        self.assertEqual(result["model"], "gpt-4.1")
        self.assertEqual(result["available_models"], ["gpt-4.1"])
        available_models.assert_called_once()

    @patch("paper_research.web_api._available_models")
    def test_read_settings_separates_model_lists(self, available_models: MagicMock) -> None:
        available_models.side_effect = [["ollama-model"], ["api-model"], ["ollama-model"]]

        with tempfile.TemporaryDirectory() as tmpdir:
            storage_dir = Path(tmpdir) / "agent_sessions"
            settings_path = storage_dir / "web_settings.json"
            storage_dir.mkdir(parents=True, exist_ok=True)
            settings_path.write_text(
                json.dumps(
                    {
                        "backend": "ollama",
                        "ollama_base_url": "http://localhost:11434/v1",
                        "ollama_model": "qwen3.5:2b",
                        "api_base_url": "https://api.example/v1",
                        "api_model": "gpt-4.1",
                        "api_key": "secret",
                    }
                ),
                encoding="utf-8",
            )

            with patch("paper_research.web_api.SESSION_STORAGE_DIR", storage_dir):
                settings = read_settings()

        self.assertEqual(settings["ollama_available_models"], ["ollama-model"])
        self.assertEqual(settings["api_available_models"], ["api-model"])
        self.assertEqual(settings["available_models"], ["ollama-model"])
        self.assertEqual(available_models.call_count, 3)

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

    def test_list_messages_attaches_progress_per_turn(self) -> None:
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
                    (1, session_id, json.dumps({"role": "user", "content": "first"}), "2026-05-19 10:00:00"),
                )
                conn.execute(
                    "INSERT INTO agent_messages VALUES (?, ?, ?, ?)",
                    (2, session_id, json.dumps({"role": "assistant", "type": "message", "content": "one"}), "2026-05-19 10:00:01"),
                )
                conn.execute(
                    "INSERT INTO agent_messages VALUES (?, ?, ?, ?)",
                    (3, session_id, json.dumps({"role": "user", "content": "second"}), "2026-05-19 10:00:02"),
                )
                conn.execute(
                    "INSERT INTO agent_messages VALUES (?, ?, ?, ?)",
                    (4, session_id, json.dumps({"role": "assistant", "type": "message", "content": "two"}), "2026-05-19 10:00:03"),
                )
                conn.commit()

            with patch("paper_research.web_api.SESSION_STORAGE_DIR", storage_dir):
                _turns_begin_turn(session_id, turn_id="turn-1", prompt="first")
                _turns_begin_turn(session_id, turn_id="turn-2", prompt="second")
                messages = list_messages(session_id)

            progress_messages = [message for message in messages if message.get("type") == "progress"]
            self.assertEqual([message["turn_index"] for message in progress_messages], [1, 2])
            self.assertEqual([message["turn_id"] for message in progress_messages], ["turn-1", "turn-2"])
            self.assertEqual(
                [(message["role"], message.get("type")) for message in messages],
                [
                    ("user", None),
                    ("assistant", "progress"),
                    ("assistant", None),
                    ("user", None),
                    ("assistant", "progress"),
                    ("assistant", None),
                ],
            )

    def test_legacy_progress_migrates_to_turn_records(self) -> None:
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
                    (1, session_id, json.dumps({"role": "user", "content": "first"}), "2026-05-19 10:00:00"),
                )
                conn.execute(
                    "INSERT INTO agent_messages VALUES (?, ?, ?, ?)",
                    (2, session_id, json.dumps({"role": "assistant", "type": "message", "content": "one"}), "2026-05-19 10:00:01"),
                )
                conn.execute(
                    "INSERT INTO agent_messages VALUES (?, ?, ?, ?)",
                    (3, session_id, json.dumps({"role": "user", "content": "second"}), "2026-05-19 10:00:02"),
                )
                conn.execute(
                    "INSERT INTO agent_messages VALUES (?, ?, ?, ?)",
                    (4, session_id, json.dumps({"role": "assistant", "type": "message", "content": "two"}), "2026-05-19 10:00:03"),
                )
                conn.commit()

            legacy_progress = {
                "session_id": session_id,
                "active": False,
                "status": "Completed",
                "updated_at": "2026-05-19T10:00:03Z",
                "final_output": "two",
                "error": "",
                "events": [
                    {
                        "kind": "user_prompt",
                        "title": "Queued request",
                        "detail": "first",
                        "created_at": "2026-05-19T10:00:00Z",
                        "level": "info",
                    },
                    {
                        "kind": "tool_start",
                        "title": "Tool call: search_arxiv",
                        "detail": "Arguments: {}",
                        "created_at": "2026-05-19T10:00:01Z",
                        "level": "info",
                    },
                    {
                        "kind": "complete",
                        "title": "Assistant response ready",
                        "detail": "one",
                        "created_at": "2026-05-19T10:00:01Z",
                        "level": "success",
                    },
                    {
                        "kind": "user_prompt",
                        "title": "Queued request",
                        "detail": "second",
                        "created_at": "2026-05-19T10:00:02Z",
                        "level": "info",
                    },
                    {
                        "kind": "tool_start",
                        "title": "Tool call: search_arxiv",
                        "detail": "Arguments: {}",
                        "created_at": "2026-05-19T10:00:03Z",
                        "level": "info",
                    },
                ],
            }
            (session_dir / "web_progress.json").write_text(json.dumps(legacy_progress, indent=2), encoding="utf-8")

            with patch("paper_research.web_api.SESSION_STORAGE_DIR", storage_dir):
                messages = list_messages(session_id)

            turns_path = session_dir / "web_turns.json"
            self.assertTrue(turns_path.exists())
            turns = json.loads(turns_path.read_text(encoding="utf-8"))
            self.assertEqual(len(turns["turns"]), 2)
            progress_messages = [message for message in messages if message.get("type") == "progress"]
            self.assertEqual([message["turn_index"] for message in progress_messages], [1, 2])
            self.assertEqual([message["turn_id"] for message in progress_messages], [
                f"{session_id}-legacy-turn-1",
                f"{session_id}-legacy-turn-2",
            ])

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
                result = run_chat_message(
                    session_id,
                    "hi",
                    WebSettings(
                        backend="ollama",
                        ollama_base_url="http://localhost:11434/v1",
                        ollama_model="qwen3.5:2b",
                        api_base_url="https://example.com/v1",
                        api_model="gpt-4.1",
                        api_key="",
                    ),
                )

            self.assertEqual(result["message"], "Final answer")
            self.assertEqual(result["final_output"], "Final answer")
            run_sync_mock.assert_called_once()

    @patch("paper_research.web_api.Runner.run_sync")
    @patch("paper_research.web_api.build_agent")
    @patch("paper_research.web_api._client_from_settings")
    def test_run_chat_message_returns_explicit_approval_request(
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

            item = SimpleNamespace(qualified_name="search_arxiv", arguments='{"query":"agent"}')
            approval_state = SimpleNamespace(approve=MagicMock(), reject=MagicMock())

            client_from_settings.return_value = object()
            build_agent_mock.return_value = object()
            run_sync_mock.return_value = SimpleNamespace(
                interruptions=[item],
                final_output="",
                to_state=MagicMock(return_value=approval_state),
            )

            with patch("paper_research.web_api.SESSION_STORAGE_DIR", storage_dir):
                result = run_chat_message(
                    session_id,
                    "hi",
                    WebSettings(
                        backend="ollama",
                        ollama_base_url="http://localhost:11434/v1",
                        ollama_model="qwen3.5:2b",
                        api_base_url="https://example.com/v1",
                        api_model="gpt-4.1",
                        api_key="",
                    ),
                )

            self.assertTrue(result["approval_required"])
            self.assertEqual(result["approval"]["items"][0]["tool_name"], "search_arxiv")
            approval_state.approve.assert_not_called()
            approval_state.reject.assert_not_called()
            run_sync_mock.assert_called_once()

    @patch("paper_research.web_api.Runner.run_sync")
    @patch("paper_research.web_api.build_agent")
    @patch("paper_research.web_api._client_from_settings")
    def test_respond_to_approval_can_resume_or_deny(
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

            item = SimpleNamespace(qualified_name="search_arxiv", arguments='{"query":"agent"}')
            approval_state = SimpleNamespace(approve=MagicMock(), reject=MagicMock())
            first_result = SimpleNamespace(
                interruptions=[item],
                final_output="",
                to_state=MagicMock(return_value=approval_state),
            )
            second_result = SimpleNamespace(interruptions=[], final_output="Final answer")

            client_from_settings.return_value = object()
            build_agent_mock.return_value = object()
            run_sync_mock.side_effect = [first_result, second_result]

            with patch("paper_research.web_api.SESSION_STORAGE_DIR", storage_dir):
                pending = run_chat_message(
                    session_id,
                    "hi",
                    WebSettings(
                        backend="ollama",
                        ollama_base_url="http://localhost:11434/v1",
                        ollama_model="qwen3.5:2b",
                        api_base_url="https://example.com/v1",
                        api_model="gpt-4.1",
                        api_key="",
                    ),
                )
                approval_id = pending["approval"]["approval_id"]
                response = WebAppStore().respond_to_approval(session_id, approval_id, "approve")

            self.assertEqual(response["final_output"], "Final answer")
            self.assertEqual(run_sync_mock.call_count, 2)
            approval_state.approve.assert_called_once_with(item)

    @patch("paper_research.web_api.Runner.run_sync")
    @patch("paper_research.web_api.build_agent")
    @patch("paper_research.web_api._client_from_settings")
    def test_respond_to_approval_can_deny(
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

            item = SimpleNamespace(qualified_name="search_arxiv", arguments='{"query":"agent"}')
            approval_state = SimpleNamespace(approve=MagicMock(), reject=MagicMock())
            first_result = SimpleNamespace(
                interruptions=[item],
                final_output="",
                to_state=MagicMock(return_value=approval_state),
            )

            client_from_settings.return_value = object()
            build_agent_mock.return_value = object()
            run_sync_mock.return_value = first_result

            with patch("paper_research.web_api.SESSION_STORAGE_DIR", storage_dir):
                pending = run_chat_message(
                    session_id,
                    "hi",
                    WebSettings(
                        backend="ollama",
                        ollama_base_url="http://localhost:11434/v1",
                        ollama_model="qwen3.5:2b",
                        api_base_url="https://example.com/v1",
                        api_model="gpt-4.1",
                        api_key="",
                    ),
                )
                approval_id = pending["approval"]["approval_id"]
                response = WebAppStore().respond_to_approval(session_id, approval_id, "deny")

            self.assertFalse(response["approval_required"])
            self.assertEqual(response["final_output"], "")
            self.assertEqual(run_sync_mock.call_count, 1)
            approval_state.reject.assert_called_once()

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
                    WebSettings(
                        backend="ollama",
                        ollama_base_url="http://localhost:11434/v1",
                        ollama_model="qwen3.5:2b",
                        api_base_url="https://example.com/v1",
                        api_model="gpt-4.1",
                        api_key="",
                    ),
                )

            history_json_path = session_dir / "history.json"
            self.assertTrue(history_json_path.exists())
            history = json.loads(history_json_path.read_text(encoding="utf-8"))
            self.assertEqual(history["sqlite_path"], str(db_path))
            self.assertGreaterEqual(history["message_count"], 1)

    def test_progress_hook_exports_history_json_on_tool_end(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            storage_dir = Path(tmpdir) / "agent_sessions"
            session_dir = storage_dir / "session-test"
            session_dir.mkdir(parents=True, exist_ok=True)
            db_path = session_dir / "history.sqlite"
            with sqlite3.connect(db_path) as conn:
                conn.execute(
                    "CREATE TABLE agent_messages (id INTEGER PRIMARY KEY, session_id TEXT, message_data TEXT, created_at TEXT)"
                )
                conn.commit()

            with patch("paper_research.web_api.SESSION_STORAGE_DIR", storage_dir):
                _turns_begin_turn("session-test", turn_id="turn-1", prompt="find papers")
                hook = RunProgressHooks(session_id="session-test", turn_id="turn-1")
                context = type("Context", (), {"context": type("Inner", (), {"history_db_path": db_path})()})()
                tool = type("Tool", (), {"name": "search_arxiv"})()
                with patch("paper_research.web_api.export_history_json_for_context") as export_history:
                    asyncio.run(hook.on_tool_end(context, object(), tool, "{}"))

            export_history.assert_called_once()

    def test_progress_hooks_record_visible_activity(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            storage_dir = Path(tmpdir) / "agent_sessions"
            session_id = "session-test"
            session_dir = storage_dir / session_id
            session_dir.mkdir(parents=True, exist_ok=True)

            with patch("paper_research.web_api.SESSION_STORAGE_DIR", storage_dir):
                _turns_begin_turn(session_id, turn_id="turn-1", prompt="find papers about agents")
                hooks = RunProgressHooks(session_id=session_id, turn_id="turn-1")
                asyncio.run(
                    hooks.on_llm_start(
                        SimpleNamespace(),
                        SimpleNamespace(model=SimpleNamespace(model="qwen3.5:2b")),
                        None,
                        [1, 2, 3],
                    )
                )
                asyncio.run(
                    hooks.on_tool_start(
                        SimpleNamespace(qualified_tool_name="search_arxiv", tool_arguments='{"query":"agent"}'),
                        SimpleNamespace(),
                        SimpleNamespace(name="search_arxiv"),
                    )
                )
                asyncio.run(
                    hooks.on_tool_end(
                        SimpleNamespace(qualified_tool_name="search_arxiv"),
                        SimpleNamespace(),
                        SimpleNamespace(name="search_arxiv"),
                        '{"count": 3}',
                    )
                )

                progress = read_session_progress(session_id)

            self.assertTrue(progress["events"])
            titles = [event["title"] for event in progress["events"]]
            self.assertIn("Model request started", titles[0])
            self.assertTrue(any("Tool call: search_arxiv" in title for title in titles))
            self.assertTrue(any("Tool finished: search_arxiv" in title for title in titles))

    def test_progress_hooks_use_resume_label_for_approval_resumes(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            storage_dir = Path(tmpdir) / "agent_sessions"
            session_dir = storage_dir / "session-test"
            session_dir.mkdir(parents=True, exist_ok=True)

            with patch("paper_research.web_api.SESSION_STORAGE_DIR", storage_dir):
                hook = RunProgressHooks(
                    session_id="session-test",
                    turn_id="turn-1",
                    agent_start_label="Agent resumed after tool call approval: Paper Research Agent",
                )
                with patch("paper_research.web_api._turns_append") as turns_append:
                    asyncio.run(hook.on_agent_start(SimpleNamespace(), SimpleNamespace(name="Paper Research Agent")))

            turns_append.assert_called_once()
            self.assertEqual(turns_append.call_args.kwargs["title"], "Agent resumed after tool call approval: Paper Research Agent")

    def test_format_json_preview_handles_unserializable_objects(self) -> None:
        preview = _format_json_preview({"bad": {1}})
        self.assertIn("bad", preview)


if __name__ == "__main__":
    unittest.main()
