from __future__ import annotations

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from paper_research.cli import _handle_interruptions, load_context, run_with_interruptions


class CliRegressionTests(unittest.TestCase):
    def test_load_context_rejects_ambiguous_default_bibliography(self) -> None:
        args = SimpleNamespace(
            prompt=[],
            model=None,
            state_file=".paper_research_session.json",
            history_db=None,
            bibliography="./bibliography",
            pdf_dir=None,
            download_pdfs=False,
            interactive=False,
        )

        with self.assertRaisesRegex(ValueError, "ambiguous|directory"):
            load_context(args)

    @patch("paper_research.cli.SQLiteSession")
    @patch("paper_research.cli.load_client")
    @patch("paper_research.cli.resolve_model_name", side_effect=lambda model: model)
    @patch("paper_research.cli.build_agent")
    @patch("paper_research.cli.Runner.run_sync")
    @patch(
        "paper_research.cli._handle_interruptions",
        return_value=(None, "Bibliography write cancelled because approval was denied."),
    )
    def test_run_with_interruptions_stops_after_denial(
        self,
        handle_interruptions: MagicMock,
        run_sync: MagicMock,
        build_agent: MagicMock,
        resolve_model_name: MagicMock,
        load_client: MagicMock,
        sqlite_session: MagicMock,
    ) -> None:
        context = SimpleNamespace(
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
    @patch("paper_research.cli._prompt_for_approval", return_value=True)
    def test_run_with_interruptions_omits_context_when_resuming(
        self,
        prompt_for_approval: MagicMock,
        run_sync: MagicMock,
        build_agent: MagicMock,
        resolve_model_name: MagicMock,
        load_client: MagicMock,
        sqlite_session: MagicMock,
    ) -> None:
        context = SimpleNamespace(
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


if __name__ == "__main__":
    unittest.main()
