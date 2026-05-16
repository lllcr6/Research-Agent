from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path

from agents.tool_context import ToolContext
from paper_research.bibliography import remove_bibliography_entry as remove_bibliography_entry_file
from paper_research.context import ResearchContext
from paper_research.bibliography import write_bibliography
from paper_research.models import Paper
from paper_research.tools import remove_bibliography_entry
from paper_research.tools import select_papers
from paper_research.tools import unselect_paper
from paper_research.tools import write_bibliography_tool
from paper_research.session import ResearchSession


class WriteBibliographyToolTests(unittest.TestCase):
    def test_schema_requires_explicit_path(self) -> None:
        required = write_bibliography_tool.params_json_schema["required"]
        self.assertIn("path", required)

    def test_description_forbids_null_path(self) -> None:
        description = write_bibliography_tool.description or ""
        self.assertIn("Never pass null for path", description)

    def test_select_papers_schema_no_longer_accepts_mode(self) -> None:
        properties = select_papers.params_json_schema["properties"]
        self.assertNotIn("mode", properties)

    def test_search_arxiv_schema_restricts_sort_by_values(self) -> None:
        from paper_research.tools import search_arxiv

        sort_by = search_arxiv.params_json_schema["properties"]["sort_by"]
        self.assertEqual(sort_by["enum"], ["relevance", "recent"])

    def test_overwrite_replaces_existing_bibliography_contents(self) -> None:
        old_paper = _paper("2501.00001v1", "Old paper")
        new_paper = _paper("2501.00002v1", "New paper")

        with tempfile.TemporaryDirectory() as tmpdir:
            bib_path = Path(tmpdir) / "references.bib"
            write_bibliography(bib_path, [old_paper], append=True)
            result = write_bibliography(bib_path, [new_paper], append=False)

            text = bib_path.read_text(encoding="utf-8")
            self.assertEqual(result["written_ids"], ["2501.00002"])
            self.assertIn("New paper", text)
            self.assertNotIn("Old paper", text)
            self.assertEqual(text.count("@misc{"), 1)

    def test_remove_bibliography_entry_deletes_matching_entry(self) -> None:
        keep_paper = _paper("2501.00001v1", "Keep paper")
        remove_paper = _paper("2501.00002v1", "Remove paper")

        with tempfile.TemporaryDirectory() as tmpdir:
            bib_path = Path(tmpdir) / "references.bib"
            write_bibliography(bib_path, [keep_paper, remove_paper], append=False)

            result = remove_bibliography_entry_file(bib_path, "2501.00002v3")

            text = bib_path.read_text(encoding="utf-8")
            self.assertEqual(result["removed_ids"], ["2501.00002"])
            self.assertIn("Keep paper", text)
            self.assertNotIn("Remove paper", text)
            self.assertEqual(text.count("@misc{"), 1)

    def test_remove_bibliography_entry_returns_not_found_when_missing(self) -> None:
        keep_paper = _paper("2501.00001v1", "Keep paper")

        with tempfile.TemporaryDirectory() as tmpdir:
            bib_path = Path(tmpdir) / "references.bib"
            write_bibliography(bib_path, [keep_paper], append=False)

            result = remove_bibliography_entry_file(bib_path, "2501.99999")

            text = bib_path.read_text(encoding="utf-8")
            self.assertEqual(result["removed_ids"], [])
            self.assertIn("Keep paper", text)


class UnselectPaperToolTests(unittest.TestCase):
    def make_ctx(self, *, selected_ids: list[str], indexed_papers: list[Paper]) -> ToolContext:
        session = ResearchSession(selected_ids=list(selected_ids))
        session.index_papers(indexed_papers)
        context = ResearchContext(
            session_id="test",
            session=session,
            state_path=None,
            history_db_path=None,
            history_session_id="test",
        )
        return ToolContext(
            context=context,
            tool_name="unselect_paper",
            tool_call_id="test-call",
            tool_arguments="{}",
        )

    def test_unselect_paper_removes_selected_id(self) -> None:
        keep_paper = _paper("2501.00001v1", "Keep paper")
        remove_paper = _paper("2501.00002v1", "Remove paper")
        ctx = self.make_ctx(
            selected_ids=[keep_paper.normalized_id, remove_paper.normalized_id],
            indexed_papers=[keep_paper, remove_paper],
        )

        result = asyncio.run(unselect_paper.on_invoke_tool(ctx, '{"arxiv_id":"2501.00002"}'))

        self.assertEqual(result["status"], "removed")
        self.assertEqual(result["selected_ids"], ["2501.00001"])
        self.assertEqual([paper["arxiv_id"] for paper in result["selected_papers"]], ["2501.00001v1"])

    def test_unselect_paper_returns_not_found_when_missing(self) -> None:
        paper = _paper("2501.00001v1", "Keep paper")
        ctx = self.make_ctx(selected_ids=[paper.normalized_id], indexed_papers=[paper])

        result = asyncio.run(unselect_paper.on_invoke_tool(ctx, '{"arxiv_id":"2501.99999"}'))

        self.assertEqual(result["status"], "not_found")
        self.assertEqual(result["selected_ids"], ["2501.00001"])

    def test_unselect_paper_normalizes_versioned_ids(self) -> None:
        paper = _paper("2501.00002v1", "Remove paper")
        ctx = self.make_ctx(selected_ids=["2501.00002"], indexed_papers=[paper])

        result = asyncio.run(unselect_paper.on_invoke_tool(ctx, '{"arxiv_id":"2501.00002v3"}'))

        self.assertEqual(result["status"], "removed")
        self.assertEqual(result["selected_ids"], [])


class RemoveBibliographyEntryToolTests(unittest.TestCase):
    def make_ctx(self) -> ToolContext:
        context = ResearchContext(
            session_id="test",
            session=ResearchSession(),
            state_path=None,
            history_db_path=None,
            history_session_id="test",
        )
        return ToolContext(
            context=context,
            tool_name="remove_bibliography_entry",
            tool_call_id="test-call",
            tool_arguments="{}",
        )

    def test_remove_bibliography_entry_tool_removes_entry(self) -> None:
        keep_paper = _paper("2501.00001v1", "Keep paper")
        remove_paper = _paper("2501.00002v1", "Remove paper")
        ctx = self.make_ctx()

        with tempfile.TemporaryDirectory() as tmpdir:
            bib_path = Path(tmpdir) / "references.bib"
            write_bibliography(bib_path, [keep_paper, remove_paper], append=False)

            result = asyncio.run(
                remove_bibliography_entry.on_invoke_tool(
                    ctx,
                    f'{{"path":"{bib_path}","arxiv_id":"2501.00002"}}',
                )
            )

            text = bib_path.read_text(encoding="utf-8")
            self.assertEqual(result["status"], "removed")
            self.assertEqual(result["removed_ids"], ["2501.00002"])
            self.assertNotIn("Remove paper", text)

    def test_remove_bibliography_entry_tool_returns_not_found(self) -> None:
        keep_paper = _paper("2501.00001v1", "Keep paper")
        ctx = self.make_ctx()

        with tempfile.TemporaryDirectory() as tmpdir:
            bib_path = Path(tmpdir) / "references.bib"
            write_bibliography(bib_path, [keep_paper], append=False)

            result = asyncio.run(
                remove_bibliography_entry.on_invoke_tool(
                    ctx,
                    f'{{"path":"{bib_path}","arxiv_id":"2501.99999"}}',
                )
            )

            text = bib_path.read_text(encoding="utf-8")
            self.assertEqual(result["status"], "not_found")
            self.assertEqual(result["removed_ids"], [])
            self.assertIn("Keep paper", text)


def _paper(arxiv_id: str, title: str) -> Paper:
    return Paper(
        arxiv_id=arxiv_id,
        title=title,
        authors=["Test Author"],
        published="2025-01-01T00:00:00Z",
        updated="2025-01-01T00:00:00Z",
        summary=f"Summary for {title}",
        categories=["cs.AI"],
        abs_url=f"https://arxiv.org/abs/{arxiv_id}",
        pdf_url=f"https://arxiv.org/pdf/{arxiv_id}.pdf",
    )


if __name__ == "__main__":
    unittest.main()
