from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from paper_research.launcher import main


class LauncherTests(unittest.TestCase):
    @patch("paper_research.launcher.run_web_app")
    @patch("paper_research.launcher.build_arg_parser")
    def test_main_opens_browser_launcher(self, build_arg_parser: MagicMock, run_web_app: MagicMock) -> None:
        build_arg_parser.return_value.parse_args.return_value = SimpleNamespace(host="0.0.0.0", port=8123)

        main()

        run_web_app.assert_called_once_with(host="0.0.0.0", port=8123, open_browser=True)
