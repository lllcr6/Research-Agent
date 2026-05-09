from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from evaluation.cli import build_parser
from evaluation.models import VariantSpec
from evaluation.runner import evaluate_all


class EvaluationRunnerTests(unittest.TestCase):
    @patch("evaluation.runner.evaluate_grounding_suite")
    @patch("evaluation.runner.evaluate_workflow_suite")
    def test_evaluate_all_writes_single_combined_report(
        self,
        evaluate_workflow_suite,
        evaluate_grounding_suite,
    ) -> None:
        evaluate_workflow_suite.return_value = {
            "variants": [
                {
                    "variant": {"name": "baseline", "model": "model-a", "tool_profile": "real-model"},
                    "scenarios": [
                        {
                            "scenario_id": "workflow-a",
                            "score_summary": {"avg": 1.0, "max": 1.0, "min": 1.0},
                            "average_duration_seconds": 1.5,
                            "trial_count": 2,
                            "total_input_tokens": 120,
                            "total_output_tokens": 30,
                            "trials": [],
                        }
                    ],
                }
            ]
        }
        evaluate_grounding_suite.return_value = {
            "variants": [
                {
                    "variant": {"name": "baseline", "model": "model-a", "tool_profile": "real-model"},
                    "scenarios": [
                        {
                            "scenario_id": "grounding-a",
                            "score_summary": {"avg": 0.0, "max": 0.0, "min": 0.0},
                            "average_duration_seconds": 2.5,
                            "trial_count": 1,
                            "total_input_tokens": 200,
                            "total_output_tokens": 40,
                            "trials": [],
                        }
                    ],
                }
            ]
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = Path(tmpdir) / "report.json"
            artifacts_dir = Path(tmpdir) / "artifacts"
            report = evaluate_all(
                [VariantSpec(name="baseline", model="model-a", tool_profile="real-model")],
                artifacts_dir=artifacts_dir,
                output_path=output_path,
            )

            self.assertTrue(output_path.exists())
            saved = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(len(saved["variants"]), 1)
            self.assertEqual(len(saved["variants"][0]["scenarios"]), 2)
            self.assertNotIn("name", saved["variants"][0]["variant"])
            self.assertEqual(report["variants"][0]["summary"]["overall_scenarios"], 2)
            self.assertEqual(report["variants"][0]["summary"]["overall_score_summary"]["avg"], 0.5)
            self.assertAlmostEqual(report["variants"][0]["summary"]["overall_average_duration_seconds"], (1.5 * 2 + 2.5) / 3)
            self.assertEqual(report["variants"][0]["summary"]["total_input_tokens"], 320)
            self.assertEqual(report["variants"][0]["summary"]["total_output_tokens"], 70)
            self.assertNotIn("workflow_report_path", saved)
            self.assertNotIn("grounding_report_path", saved)
            self.assertEqual(Path(saved["artifacts_dir"]), artifacts_dir)
            summary_path = artifacts_dir / "model-a" / "summary.json"
            self.assertTrue(summary_path.exists())
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
            self.assertEqual(len(summary["scenarios"]), 2)
            self.assertNotIn("name", summary["variant"])
            self.assertEqual(summary["summary"]["overall_score_summary"]["avg"], 0.5)
            self.assertAlmostEqual(summary["summary"]["overall_average_duration_seconds"], (1.5 * 2 + 2.5) / 3)
            self.assertEqual(summary["summary"]["total_input_tokens"], 320)
            self.assertEqual(summary["summary"]["total_output_tokens"], 70)
            self.assertEqual(summary["scenarios"][0]["score_summary"]["avg"], 1.0)
            self.assertEqual(summary["scenarios"][0]["average_duration_seconds"], 1.5)
            self.assertEqual(summary["scenarios"][0]["total_input_tokens"], 120)

    def test_cli_parser_uses_single_command_interface(self) -> None:
        parser = build_parser()
        args = parser.parse_args(["--model", "api-gpt-oss-120b", "--output", "evaluation/report.json"])
        self.assertEqual(args.model, "api-gpt-oss-120b")
        self.assertEqual(args.output, "evaluation/report.json")
        self.assertFalse(hasattr(args, "mode"))


if __name__ == "__main__":
    unittest.main()
