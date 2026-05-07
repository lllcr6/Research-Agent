from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from paper_research.context import ResearchContext
from paper_research.session import ResearchSession


class ResearchContextPathTests(unittest.TestCase):
    def make_context(self) -> ResearchContext:
        return ResearchContext(
            session_id="test",
            session=ResearchSession(),
            state_path=None,
            history_db_path=None,
            history_session_id="test",
        )

    def test_accepts_explicit_bibtex_file_path(self) -> None:
        context = self.make_context()
        resolved = context.normalize_bibliography_path("./bibliography/references.bib")
        self.assertEqual(resolved, Path("./bibliography/references.bib"))

    def test_rejects_directory_path(self) -> None:
        context = self.make_context()
        with tempfile.TemporaryDirectory() as tmpdir:
            with self.assertRaisesRegex(ValueError, "directory"):
                context.normalize_bibliography_path(tmpdir)

    def test_rejects_ambiguous_suffixless_path(self) -> None:
        context = self.make_context()
        with self.assertRaisesRegex(ValueError, "ambiguous|directory"):
            context.normalize_bibliography_path("./bibliography")


if __name__ == "__main__":
    unittest.main()
