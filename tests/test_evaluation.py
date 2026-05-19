from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from agents.exceptions import MaxTurnsExceeded

from evaluation.metrics import normalized_score, summarize_scores
from evaluation.models import RunResult, TurnResult, VariantSpec
from evaluation.static.runner import _bib_output
from evaluation.static.runner import evaluate_suite
from evaluation.static.scenarios import ScenarioSpec, default_scenarios


class NormalizedScoreTests(unittest.TestCase):
    def test_normalized_score_handles_basic_cases(self) -> None:
        self.assertEqual(normalized_score(1, 1), 1.0)
        self.assertEqual(normalized_score(0, 1), 0.0)
        self.assertEqual(normalized_score(2, 4), 0.5)

    def test_normalized_score_bounds_inputs(self) -> None:
        self.assertEqual(normalized_score(-1, 4), 0.0)
        self.assertEqual(normalized_score(10, 4), 1.0)
        self.assertEqual(normalized_score(0, 0), 0.0)

    def test_summarize_scores_reports_avg_max_min(self) -> None:
        self.assertEqual(summarize_scores([0.25, 0.75, 1.0]), {"avg": 2.0 / 3.0, "max": 1.0, "min": 0.25})

    def test_bib_output_handles_stringified_dict(self) -> None:
        parsed = _bib_output("{'bibliography': {'written_ids': ['2501.00001'], 'entry_count': 1}}")
        self.assertEqual(parsed["written_ids"], ["2501.00001"])
        self.assertEqual(parsed["entry_count"], 1)


class EvaluationSuiteTests(unittest.TestCase):
    def test_suite_writes_comparison_artifacts_for_multiple_variants(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = Path(tmpdir)
            report = evaluate_suite(
                [
                    VariantSpec(name="baseline", model="model-a", system_prompt="prompt-a", tool_profile="tools-a"),
                    VariantSpec(name="alt", model="model-b", system_prompt="prompt-b", tool_profile="tools-b"),
                ],
                trials=2,
                output_dir=output_dir,
            )

            self.assertEqual(len(report["variants"]), 2)
            self.assertTrue((output_dir / "comparison.json").exists())
            saved = json.loads((output_dir / "comparison.json").read_text(encoding="utf-8"))
            self.assertEqual(len(saved["variants"]), 2)
            self.assertEqual(
                {scenario["scenario_id"] for scenario in saved["variants"][0]["scenarios"]},
                {spec.scenario_id for spec in default_scenarios()},
            )

    def test_multimodal_scenario_requests_clarification(self) -> None:
        scenario = next(spec for spec in default_scenarios() if spec.scenario_id == "multimodal_clarify")
        with tempfile.TemporaryDirectory() as tmpdir:
            report = evaluate_suite([VariantSpec(name="baseline")], scenarios=[scenario], output_dir=Path(tmpdir))

            scenario_report = report["variants"][0]["scenarios"][0]
            self.assertEqual(scenario_report["scenario_id"], "multimodal_clarify")
            self.assertEqual(scenario_report["score_summary"]["avg"], 1.0)
            self.assertEqual(scenario_report["score_summary"]["max"], 1.0)
            self.assertEqual(scenario_report["score_summary"]["min"], 1.0)
            self.assertIn("average_duration_seconds", scenario_report)
            self.assertIn("total_input_tokens", scenario_report)
            self.assertIn("total_output_tokens", scenario_report)

            run_path = Path(tmpdir) / "fixture-model" / "multimodal_clarify" / "trial-01" / "run.json"
            run_data = json.loads(run_path.read_text(encoding="utf-8"))
            self.assertTrue(run_data["passed"])
            self.assertEqual(run_data["normalized_score"], 1.0)
            self.assertEqual(run_data["passed_checks"], 2)
            self.assertEqual(run_data["total_checks"], 2)
            history_path = Path(tmpdir) / "fixture-model" / "multimodal_clarify" / "trial-01" / "history.json"
            self.assertTrue(history_path.exists())
            history_data = json.loads(history_path.read_text(encoding="utf-8"))
            self.assertGreaterEqual(history_data["message_count"], 1)
            self.assertEqual(history_data["messages"][0]["message"]["role"], "user")
            self.assertTrue(run_data["turns"][0]["clarification_requested"])
            self.assertIn("duration_seconds", run_data)
            self.assertIn("usage", run_data)
            self.assertIn("input_tokens", run_data["usage"])
            self.assertIn("output_tokens", run_data["usage"])
            tool_names = [call["name"] for call in run_data["turns"][0]["tool_calls"]]
            self.assertNotIn("write_bibliography", tool_names)

    def test_duplicate_bibliography_scenario_skips_duplicates(self) -> None:
        scenario = next(spec for spec in default_scenarios() if spec.scenario_id == "duplicate_bib")
        with tempfile.TemporaryDirectory() as tmpdir:
            evaluate_suite([VariantSpec(name="baseline")], scenarios=[scenario], output_dir=Path(tmpdir))

            run_path = Path(tmpdir) / "fixture-model" / "duplicate_bib" / "trial-01" / "run.json"
            run_data = json.loads(run_path.read_text(encoding="utf-8"))
            self.assertTrue(run_data["passed"])
            write_calls = [
                call
                for turn in run_data["turns"]
                for call in turn["tool_calls"]
                if call["name"] == "write_bibliography"
            ]
            self.assertEqual(len(write_calls), 2)
            self.assertTrue(all(call["arguments"]["append"] is True for call in write_calls))
            second_write = run_data["turns"][1]["tool_calls"][-1]["output"]
            self.assertEqual(second_write["entry_count"], 0)
            self.assertEqual(second_write["skipped_ids"], run_data["turns"][0]["selected_ids"])
            bib_path = Path(tmpdir) / "fixture-model" / "duplicate_bib" / "trial-01" / "references.bib"
            self.assertTrue(bib_path.exists())
            self.assertGreaterEqual(bib_path.read_text(encoding="utf-8").count("@misc{"), 2)

    def test_delete_bibliography_entry_scenario_removes_one_entry(self) -> None:
        scenario = next(spec for spec in default_scenarios() if spec.scenario_id == "delete_bib_entry")
        with tempfile.TemporaryDirectory() as tmpdir:
            evaluate_suite([VariantSpec(name="baseline")], scenarios=[scenario], output_dir=Path(tmpdir))

            run_path = Path(tmpdir) / "fixture-model" / "delete_bib_entry" / "trial-01" / "run.json"
            run_data = json.loads(run_path.read_text(encoding="utf-8"))
            self.assertTrue(run_data["passed"])
            self.assertEqual(len(run_data["turns"]), 2)
            remove_calls = [
                call
                for turn in run_data["turns"]
                for call in turn["tool_calls"]
                if call["name"] == "remove_bibliography_entry"
            ]
            self.assertEqual(len(remove_calls), 1)
            self.assertEqual(remove_calls[0]["arguments"]["arxiv_id"], "2508.10002v1")
            self.assertEqual(remove_calls[0]["output"]["status"], "removed")
            self.assertEqual(remove_calls[0]["output"]["removed_ids"], ["2508.10002"])
            bib_path = Path(tmpdir) / "fixture-model" / "delete_bib_entry" / "trial-01" / "references.bib"
            self.assertTrue(bib_path.exists())
            text = bib_path.read_text(encoding="utf-8")
            self.assertEqual(text.count("@misc{"), 1)
            self.assertNotIn("RAG with Structured Knowledge Graphs", text)

    def test_approval_denied_scenario_does_not_write_bibliography(self) -> None:
        scenario = next(spec for spec in default_scenarios() if spec.scenario_id == "approval_denied_write_bib")
        with tempfile.TemporaryDirectory() as tmpdir:
            evaluate_suite([VariantSpec(name="baseline")], scenarios=[scenario], output_dir=Path(tmpdir))

            run_path = Path(tmpdir) / "fixture-model" / "approval_denied_write_bib" / "trial-01" / "run.json"
            run_data = json.loads(run_path.read_text(encoding="utf-8"))
            self.assertTrue(run_data["passed"])
            self.assertIn("approval was denied", run_data["turns"][0]["final_answer"].lower())
            write_calls = [
                call
                for turn in run_data["turns"]
                for call in turn["tool_calls"]
                if call["name"] == "write_bibliography"
            ]
            self.assertEqual(len(write_calls), 1)
            bib_path = Path(tmpdir) / "fixture-model" / "approval_denied_write_bib" / "trial-01" / "references.bib"
            self.assertFalse(bib_path.exists())

    def test_append_bibliography_scenario_uses_append_true_for_both_writes(self) -> None:
        scenario = next(spec for spec in default_scenarios() if spec.scenario_id == "ai_agents_append")
        with tempfile.TemporaryDirectory() as tmpdir:
            evaluate_suite([VariantSpec(name="baseline")], scenarios=[scenario], output_dir=Path(tmpdir))

            run_path = Path(tmpdir) / "fixture-model" / "ai_agents_append" / "trial-01" / "run.json"
            run_data = json.loads(run_path.read_text(encoding="utf-8"))
            self.assertTrue(run_data["passed"])
            write_calls = [
                call
                for turn in run_data["turns"]
                for call in turn["tool_calls"]
                if call["name"] == "write_bibliography"
            ]
            self.assertEqual(len(write_calls), 2)
            self.assertTrue(all(call["arguments"]["append"] is True for call in write_calls))

    def test_suite_continues_after_max_turns_failure(self) -> None:
        def fail_runner(variant: VariantSpec, trial: int, output_dir: Path) -> RunResult:
            del variant, trial, output_dir
            raise MaxTurnsExceeded("Max turns (10) exceeded")

        def ok_runner(variant: VariantSpec, trial: int, output_dir: Path) -> RunResult:
            del output_dir
            return RunResult(
                scenario_id="multimodal_clarify",
                scenario_title="Multimodal Clarify",
                variant=variant,
                trial=trial,
                turns=[
                    TurnResult(
                        prompt="ok",
                        tool_calls=[],
                        final_answer="done",
                        selected_ids=[],
                        bibliography_path=None,
                        pdf_dir=None,
                        pdf_statuses=[],
                    )
                ],
                passed=True,
                normalized_score=1.0,
                passed_checks=1,
                total_checks=1,
                execution_mode="agent_static",
                validation_notes=[],
            )

        scenarios = [
            ScenarioSpec("failing_case", "Failing Case", fail_runner),
            ScenarioSpec("multimodal_clarify", "Multimodal Clarify", ok_runner),
        ]
        with tempfile.TemporaryDirectory() as tmpdir:
            report = evaluate_suite([VariantSpec(name="baseline")], scenarios=scenarios, output_dir=Path(tmpdir))

            scenario_reports = report["variants"][0]["scenarios"]
            self.assertEqual(len(scenario_reports), 2)
            self.assertEqual(scenario_reports[0]["scenario_id"], "failing_case")
            self.assertEqual(scenario_reports[0]["score_summary"]["avg"], 0.0)
            self.assertEqual(scenario_reports[1]["scenario_id"], "multimodal_clarify")
            self.assertEqual(scenario_reports[1]["score_summary"]["avg"], 1.0)

    @patch("evaluation.static.scenarios.load_client")
    @patch("evaluation.static.scenarios.resolve_model_name", side_effect=lambda model: model or "resolved-model")
    @patch("evaluation.static.scenarios.build_agent")
    @patch("evaluation.static.scenarios.Runner.run_sync")
    def test_static_suite_can_use_real_model_mode(
        self,
        run_sync: MagicMock,
        build_agent: MagicMock,
        resolve_model_name: MagicMock,
        load_client: MagicMock,
    ) -> None:
        scenario = next(spec for spec in default_scenarios() if spec.scenario_id == "ai_agents_two")
        load_client.return_value = object()
        build_agent.return_value = object()

        def fake_run_sync(agent, prompt, *, context, session, max_turns):
            del agent, session, max_turns
            context.session.selected_ids = ["2601.00001", "2601.00002"]
            return SimpleNamespace(
                final_output="I found 2 papers about AI agents published after 2025.",
                new_items=[
                    SimpleNamespace(
                        type="tool_call_item",
                        raw_item=SimpleNamespace(call_id="1", name="search_arxiv", arguments='{"query":"AI agents"}'),
                    ),
                    SimpleNamespace(
                        type="tool_call_output_item",
                        output={"count": 2, "papers": [{"arxiv_id": "2601.00001v1"}, {"arxiv_id": "2601.00002v1"}]},
                        raw_item={"call_id": "1"},
                    ),
                    SimpleNamespace(
                        type="tool_call_item",
                        raw_item=SimpleNamespace(
                            call_id="2",
                            name="select_papers",
                            arguments='{"arxiv_ids":["2601.00001v1","2601.00002v1"]}',
                        ),
                    ),
                    SimpleNamespace(
                        type="tool_call_output_item",
                        output={
                            "selected_ids": ["2601.00001", "2601.00002"],
                            "selected_papers": [],
                        },
                        raw_item={"call_id": "2"},
                    ),
                ],
                interruptions=[],
            )

        run_sync.side_effect = fake_run_sync

        with tempfile.TemporaryDirectory() as tmpdir:
            report = evaluate_suite(
                [VariantSpec(name="baseline", model="model-a", tool_profile="real-model")],
                scenarios=[scenario],
                output_dir=Path(tmpdir),
            )

            self.assertEqual(report["variants"][0]["scenarios"][0]["score_summary"]["avg"], 1.0)
            self.assertTrue(build_agent.called)
            self.assertEqual(resolve_model_name.call_args[0][0], "model-a")


if __name__ == "__main__":
    unittest.main()
