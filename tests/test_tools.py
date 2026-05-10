from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from paper_research.bibliography import write_bibliography
from paper_research.models import Paper
from paper_research.tools import select_papers
from paper_research.tools import write_bibliography_tool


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
