from __future__ import annotations
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from paper_research.cli import _handle_interruptions, load_context, run_with_interruptions


class CliRegressionTests(unittest.TestCase):
    def test_load_context_uses_session_directory_for_explicit_session_id(self) -> None:
        args = SimpleNamespace(
            prompt=[],
            model=None,
            session_id="session-one",
            history_db=None,
            pdf_dir=None,
            interactive=False,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("paper_research.cli.SESSION_STORAGE_DIR", Path(tmpdir) / "agent_sessions"):
                context = load_context(args)
            self.assertEqual(context.session_id, "session-one")
            self.assertEqual(context.history_session_id, "session-one")
            self.assertEqual(
                context.state_path,
                Path(tmpdir) / "agent_sessions" / "session-one" / "state.json",
            )
            self.assertEqual(
                context.history_db_path,
                Path(tmpdir) / "agent_sessions" / "session-one" / "history.sqlite",
            )
            self.assertTrue(context.state_path.parent.exists())
            self.assertTrue(context.history_db_path.parent.exists())

    def test_load_context_generates_fresh_session_id_when_missing(self) -> None:
        args = SimpleNamespace(
            prompt=[],
            model=None,
            session_id=None,
            history_db=None,
            pdf_dir=None,
            interactive=False,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("paper_research.cli.SESSION_STORAGE_DIR", Path(tmpdir) / "agent_sessions"):
                with patch("paper_research.cli._generate_session_id", return_value="fresh-session"):
                    context = load_context(args)
            self.assertEqual(context.session_id, "fresh-session")
            self.assertEqual(context.history_session_id, "fresh-session")
            self.assertEqual(
                context.state_path,
                Path(tmpdir) / "agent_sessions" / "fresh-session" / "state.json",
            )
            self.assertEqual(
                context.history_db_path,
                Path(tmpdir) / "agent_sessions" / "fresh-session" / "history.sqlite",
            )
            self.assertTrue(context.state_path.parent.exists())
            self.assertTrue(context.history_db_path.parent.exists())

    def test_load_context_creates_parent_directory_for_custom_history_db(self) -> None:
        args = SimpleNamespace(
            prompt=[],
            model=None,
            session_id="session-one",
            history_db="custom/history/history.sqlite",
            pdf_dir=None,
            interactive=False,
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("paper_research.cli.SESSION_STORAGE_DIR", Path(tmpdir) / "agent_sessions"):
                with patch("paper_research.cli.Path.expanduser", autospec=True, side_effect=lambda path: Path(tmpdir) / path):
                    context = load_context(args)
                self.assertEqual(
                    context.history_db_path,
                    Path(tmpdir) / "custom/history/history.sqlite",
                )
                self.assertTrue(context.history_db_path.parent.exists())

    @patch("paper_research.cli.SQLiteSession")
    @patch("paper_research.cli.load_client")
    @patch("paper_research.cli.resolve_model_name", side_effect=lambda model, backend=None: model)
    @patch("paper_research.cli.build_agent")
    @patch("paper_research.cli.Runner.run_sync")
    @patch("paper_research.cli.export_history_sqlite_to_json")
    def test_run_with_interruptions_passes_cli_backend_settings_to_client(
        self,
        export_history: MagicMock,
        run_sync: MagicMock,
        build_agent: MagicMock,
        resolve_model_name: MagicMock,
        load_client: MagicMock,
        sqlite_session: MagicMock,
    ) -> None:
        context = SimpleNamespace(
            session_id="test-session",
            history_session_id="test",
            history_db_path=Path(":memory:"),
            session=SimpleNamespace(selected_ids=[], last_results=[]),
            save=MagicMock(),
        )
        run_sync.return_value = SimpleNamespace(interruptions=[], final_output="Done")
        build_agent.return_value = object()
        sqlite_session.return_value = object()
        load_client.return_value = object()

        output = run_with_interruptions(
            context,
            "write the bibliography",
            "cli-model",
            backend="ollama",
            backend_url="http://127.0.0.1:11434/v1",
            api_key="ollama-key",
        )

        self.assertEqual(output, "Done")
        resolve_model_name.assert_called_once_with("cli-model", backend="ollama")
        load_client.assert_called_once_with(
            backend="ollama",
            backend_url="http://127.0.0.1:11434/v1",
            api_key="ollama-key",
        )
        export_history.assert_not_called()

    @patch("paper_research.cli.SQLiteSession")
    @patch("paper_research.cli.load_client")
    @patch("paper_research.cli.resolve_model_name", side_effect=lambda model: model)
    @patch("paper_research.cli.build_agent")
    @patch("paper_research.cli.Runner.run_sync")
    @patch("paper_research.cli.export_history_sqlite_to_json")
    @patch(
        "paper_research.cli._handle_interruptions",
        return_value=(None, "Bibliography write cancelled because approval was denied."),
    )
    def test_run_with_interruptions_stops_after_denial(
        self,
        handle_interruptions: MagicMock,
        export_history: MagicMock,
        run_sync: MagicMock,
        build_agent: MagicMock,
        resolve_model_name: MagicMock,
        load_client: MagicMock,
        sqlite_session: MagicMock,
    ) -> None:
        context = SimpleNamespace(
            session_id="test-session",
            history_session_id="test",
            history_db_path=Path(":memory:"),
            session=SimpleNamespace(selected_ids=[], last_results=[]),
            save=MagicMock(),
        )
        run_sync.return_value = SimpleNamespace(interruptions=["pending"], final_output="")
        build_agent.return_value = object()
        sqlite_session.return_value = object()
        load_client.return_value = object()

        output = run_with_interruptions(context, "write the bibliography", None)

        self.assertEqual(output, "Bibliography write cancelled because approval was denied.")
        self.assertEqual(run_sync.call_count, 1)
        handle_interruptions.assert_called_once()
        context.save.assert_called_once()
        export_history.assert_not_called()

    @patch("paper_research.cli._prompt_for_approval", return_value=True)
    def test_handle_interruptions_returns_resumed_state_after_approval(
        self,
        prompt_for_approval: MagicMock,
    ) -> None:
        item = object()
        state = SimpleNamespace(approve=MagicMock())
        result = SimpleNamespace(
            interruptions=[item],
            to_state=MagicMock(return_value=state),
        )

        next_input, denial_message = _handle_interruptions(result)

        self.assertIs(next_input, state)
        self.assertIsNone(denial_message)
        result.to_state.assert_called_once()
        state.approve.assert_called_once_with(item)
        prompt_for_approval.assert_called_once_with(item)

    @patch("paper_research.cli.SQLiteSession")
    @patch("paper_research.cli.load_client")
    @patch("paper_research.cli.resolve_model_name", side_effect=lambda model: model)
    @patch("paper_research.cli.build_agent")
    @patch("paper_research.cli.Runner.run_sync")
    @patch("paper_research.cli.export_history_sqlite_to_json")
    @patch("paper_research.cli._prompt_for_approval", return_value=True)
    def test_run_with_interruptions_omits_context_when_resuming(
        self,
        prompt_for_approval: MagicMock,
        export_history: MagicMock,
        run_sync: MagicMock,
        build_agent: MagicMock,
        resolve_model_name: MagicMock,
        load_client: MagicMock,
        sqlite_session: MagicMock,
    ) -> None:
        context = SimpleNamespace(
            session_id="test-session",
            history_session_id="test",
            history_db_path=Path(":memory:"),
            session=SimpleNamespace(selected_ids=[], last_results=[]),
            save=MagicMock(),
        )
        approved_state = SimpleNamespace(approve=MagicMock())
        first_result = SimpleNamespace(interruptions=[object()], final_output="", to_state=MagicMock(return_value=approved_state))
        second_result = SimpleNamespace(interruptions=[], final_output="Done", to_state=MagicMock(return_value=approved_state))
        run_sync.side_effect = [first_result, second_result]
        build_agent.return_value = object()
        sqlite_session.return_value = object()
        load_client.return_value = object()

        output = run_with_interruptions(context, "write the bibliography", None)

        self.assertEqual(output, "Done")
        self.assertEqual(run_sync.call_count, 2)
        first_call = run_sync.call_args_list[0]
        second_call = run_sync.call_args_list[1]
        self.assertIn("context", first_call.kwargs)
        self.assertIs(first_call.kwargs["context"], context)
        self.assertNotIn("context", second_call.kwargs)
        prompt_for_approval.assert_called_once()
        export_history.assert_not_called()

    @patch("paper_research.cli.SQLiteSession")
    @patch("paper_research.cli.load_client")
    @patch("paper_research.cli.resolve_model_name", side_effect=lambda model: model)
    @patch("paper_research.cli.build_agent")
    @patch("paper_research.cli.Runner.run_sync")
    @patch("paper_research.cli.export_history_sqlite_to_json")
    def test_run_with_interruptions_exports_json_beside_history_db(
        self,
        export_history: MagicMock,
        run_sync: MagicMock,
        build_agent: MagicMock,
        resolve_model_name: MagicMock,
        load_client: MagicMock,
        sqlite_session: MagicMock,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            history_db_path = Path(tmpdir) / "agent_sessions" / "test-session" / "history.sqlite"
            context = SimpleNamespace(
                session_id="test-session",
                history_session_id="test",
                history_db_path=history_db_path,
                session=SimpleNamespace(selected_ids=[], last_results=[]),
                save=MagicMock(),
            )
            run_sync.return_value = SimpleNamespace(interruptions=[], final_output="Done")
            build_agent.return_value = object()
            sqlite_session.return_value = object()
            load_client.return_value = object()

            output = run_with_interruptions(context, "write the bibliography", None)

        self.assertEqual(output, "Done")
        export_history.assert_called_once_with(
            history_db_path,
            history_db_path.with_suffix(".json"),
        )

    @patch("paper_research.cli.SQLiteSession")
    @patch("paper_research.cli.load_client")
    @patch("paper_research.cli.resolve_model_name", side_effect=lambda model: model)
    @patch("paper_research.cli.build_agent")
    @patch("paper_research.cli.Runner.run_sync")
    @patch("paper_research.cli.export_history_sqlite_to_json")
    def test_run_with_interruptions_exports_json_on_exception(
        self,
        export_history: MagicMock,
        run_sync: MagicMock,
        build_agent: MagicMock,
        resolve_model_name: MagicMock,
        load_client: MagicMock,
        sqlite_session: MagicMock,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            history_db_path = Path(tmpdir) / "agent_sessions" / "test-session" / "history.sqlite"
            context = SimpleNamespace(
                session_id="test-session",
                history_session_id="test",
                history_db_path=history_db_path,
                session=SimpleNamespace(selected_ids=[], last_results=[]),
                save=MagicMock(),
            )
            run_sync.side_effect = RuntimeError("Max turns (10) exceeded")
            build_agent.return_value = object()
            sqlite_session.return_value = object()
            load_client.return_value = object()

            with self.assertRaises(RuntimeError):
                run_with_interruptions(context, "find 3 papers about ai agent", None)

        export_history.assert_called_once_with(
            history_db_path,
            history_db_path.with_suffix(".json"),
        )


if __name__ == "__main__":
    unittest.main()
