from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from evaluation.live.grounding import PaperClaim, compare_claim_to_metadata, parse_response_claims
from evaluation.live.runner import evaluate_suite
from evaluation.live.scenarios import default_live_scenarios
from evaluation.models import VariantSpec
from paper_research.models import Paper


class LiveEvaluationTests(unittest.TestCase):
    def test_parse_response_claims_extracts_structured_bullets(self) -> None:
        text = "- A Survey of AI Agents for Scientific Workflows | Ada Lovelace and Grace Hopper | 2026 | 2601.00001v1 | https://arxiv.org/abs/2601.00001v1"
        claims = parse_response_claims(text)
        self.assertEqual(len(claims), 1)
        self.assertEqual(claims[0].arxiv_id, "2601.00001")
        self.assertEqual(claims[0].authors, ["Ada Lovelace", "Grace Hopper"])

    def test_compare_claim_to_metadata_detects_exact_grounding(self) -> None:
        claim = PaperClaim(
            title="A Survey of AI Agents for Scientific Workflows",
            authors=["Ada Lovelace", "Grace Hopper"],
            year=2026,
            arxiv_id="2601.00001v1",
            url="https://arxiv.org/abs/2601.00001v1",
            source="response",
        )
        paper = Paper(
            arxiv_id="2601.00001v1",
            title="A Survey of AI Agents for Scientific Workflows",
            authors=["Ada Lovelace", "Grace Hopper"],
            published="2026-01-10T00:00:00Z",
            updated="2026-01-12T00:00:00Z",
            summary=None,
            categories=[],
            abs_url="https://arxiv.org/abs/2601.00001v1",
            pdf_url="https://arxiv.org/pdf/2601.00001v1.pdf",
        )
        self.assertEqual(compare_claim_to_metadata(claim, paper), [])

    def test_compare_claim_to_metadata_ignores_unicode_dash_variants(self) -> None:
        claim = PaperClaim(
            title="Husky: A Unified, Open‑Source Language Agent for Multi‑Step Reasoning",
            authors=["Joongwon Kim", "Bhargavi Paranjape", "Tushar Khot", "Hannaneh Hajishirzi"],
            year=2024,
            arxiv_id="2406.06469v1",
            url="https://arxiv.org/abs/2406.06469v1",
            source="response",
        )
        paper = Paper(
            arxiv_id="2406.06469v1",
            title="Husky: A Unified, Open-Source Language Agent for Multi-Step Reasoning",
            authors=["Joongwon Kim", "Bhargavi Paranjape", "Tushar Khot", "Hannaneh Hajishirzi"],
            published="2024-06-10T17:07:25Z",
            updated="2024-06-10T17:07:25Z",
            summary=None,
            categories=[],
            abs_url="https://arxiv.org/abs/2406.06469v1",
            pdf_url="https://arxiv.org/pdf/2406.06469v1",
        )
        self.assertEqual(compare_claim_to_metadata(claim, paper), [])

    def test_compare_claim_to_metadata_ignores_unicode_dash_variants_in_authors(self) -> None:
        claim = PaperClaim(
            title="Synchronous Faithfulness Monitoring for Trustworthy Retrieval‑Augmented Generation",
            authors=["Di Wu", "Jia‑Chen Gu", "Fan Yin", "Nanyun Peng", "Kai‑Wei Chang"],
            year=2024,
            arxiv_id="2406.13692v2",
            url="https://arxiv.org/abs/2406.13692v2",
            source="response",
        )
        paper = Paper(
            arxiv_id="2406.13692v2",
            title="Synchronous Faithfulness Monitoring for Trustworthy Retrieval-Augmented Generation",
            authors=["Di Wu", "Jia-Chen Gu", "Fan Yin", "Nanyun Peng", "Kai-Wei Chang"],
            published="2024-06-19T16:42:57Z",
            updated="2024-10-03T20:55:18Z",
            summary=None,
            categories=[],
            abs_url="https://arxiv.org/abs/2406.13692v2",
            pdf_url="https://arxiv.org/pdf/2406.13692v2",
        )
        self.assertEqual(compare_claim_to_metadata(claim, paper), [])

    @patch("evaluation.live.runner.fetch_arxiv_metadata")
    @patch("evaluation.live.runner.Runner.run_sync")
    @patch("evaluation.live.runner.build_agent")
    @patch("evaluation.live.runner.load_client")
    @patch("evaluation.live.runner.resolve_model_name", side_effect=lambda model: model or "api-llama-4-scout")
    def test_live_runner_writes_grounded_artifact(
        self,
        resolve_model_name: MagicMock,
        load_client: MagicMock,
        build_agent: MagicMock,
        run_sync: MagicMock,
        fetch_arxiv_metadata: MagicMock,
    ) -> None:
        fake_result = SimpleNamespace(
            final_output=(
                "- A Survey of AI Agents for Scientific Workflows | Ada Lovelace and Grace Hopper | 2026 | 2601.00001v1 | https://arxiv.org/abs/2601.00001v1\n"
                "- Planning with Autonomous Agents | Katherine Johnson | 2026 | 2601.00002v1 | https://arxiv.org/abs/2601.00002v1"
            ),
            new_items=[
                SimpleNamespace(type="tool_call_item", tool_name="search_arxiv", call_id="1", raw_item={"name": "search_arxiv"}),
                SimpleNamespace(type="tool_call_output_item", output={"count": 1}, raw_item={"name": "search_arxiv"}),
                SimpleNamespace(type="message_output_item", raw_item={"type": "message"}),
            ],
            interruptions=[],
        )
        run_sync.return_value = fake_result
        build_agent.return_value = object()
        load_client.return_value = object()
        fetch_arxiv_metadata.return_value = {
            "2601.00001": Paper(
                arxiv_id="2601.00001v1",
                title="A Survey of AI Agents for Scientific Workflows",
                authors=["Ada Lovelace", "Grace Hopper"],
                published="2026-01-10T00:00:00Z",
                updated="2026-01-12T00:00:00Z",
                summary=None,
                categories=[],
                abs_url="https://arxiv.org/abs/2601.00001v1",
                pdf_url="https://arxiv.org/pdf/2601.00001v1.pdf",
            ),
            "2601.00002": Paper(
                arxiv_id="2601.00002v1",
                title="Planning with Autonomous Agents",
                authors=["Katherine Johnson"],
                published="2026-02-14T00:00:00Z",
                updated="2026-02-20T00:00:00Z",
                summary=None,
                categories=[],
                abs_url="https://arxiv.org/abs/2601.00002v1",
                pdf_url="https://arxiv.org/pdf/2601.00002v1.pdf",
            ),
        }

        with tempfile.TemporaryDirectory() as tmpdir:
            report = evaluate_suite(
                [VariantSpec(name="live", model="")],
                scenarios=[default_live_scenarios()[0]],
                trials=1,
                output_dir=Path(tmpdir),
            )

            scenario_report = report["variants"][0]["scenarios"][0]
            self.assertEqual(scenario_report["scenario_id"], "ai_agents_grounding")
            self.assertEqual(scenario_report["score_summary"]["avg"], 1.0)
            self.assertEqual(scenario_report["trials"][0]["required_tool_calls"], ["search_arxiv"])
            run_path = Path(tmpdir) / "live" / "ai_agents_grounding" / "trial-01" / "run.json"
            self.assertTrue(run_path.exists())
            history_path = Path(tmpdir) / "live" / "ai_agents_grounding" / "trial-01" / "history.json"
            self.assertTrue(history_path.exists())
            run_data = json.loads(run_path.read_text(encoding="utf-8"))
            history_data = json.loads(history_path.read_text(encoding="utf-8"))
            self.assertEqual(run_data["trial"], 1)
            self.assertEqual(run_data["execution_mode"], "agent_live")
            self.assertEqual(run_data["normalized_score"], 1.0)
            self.assertIn("message_count", history_data)
            self.assertIn("messages", history_data)


if __name__ == "__main__":
    unittest.main()
