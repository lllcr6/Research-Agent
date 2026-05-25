from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from paper_research.paths import get_app_data_dir, get_session_storage_dir


class PathTests(unittest.TestCase):
    def test_get_app_data_dir_honors_override(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.dict(os.environ, {"PAPER_RESEARCH_DATA_DIR": tmpdir}, clear=False):
                self.assertEqual(get_app_data_dir(), Path(tmpdir))

    def test_get_session_storage_dir_is_nested_under_app_data_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            with patch.dict(os.environ, {"PAPER_RESEARCH_DATA_DIR": tmpdir}, clear=False):
                self.assertEqual(get_session_storage_dir(), Path(tmpdir) / "agent_sessions")
