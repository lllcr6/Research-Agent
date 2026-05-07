from __future__ import annotations

import unittest

from paper_research.tools import write_bibliography_tool


class WriteBibliographyToolTests(unittest.TestCase):
    def test_schema_requires_explicit_path(self) -> None:
        required = write_bibliography_tool.params_json_schema["required"]
        self.assertIn("path", required)

    def test_description_forbids_null_path(self) -> None:
        description = write_bibliography_tool.description or ""
        self.assertIn("Never pass null for path", description)


if __name__ == "__main__":
    unittest.main()
