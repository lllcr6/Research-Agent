from __future__ import annotations

import asyncio
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from paper_research.agent import HistoryExportHooks


class AgentHookTests(unittest.TestCase):
    def test_tool_end_exports_history_json(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            history_db_path = Path(tmpdir) / "agent_sessions" / "session-one" / "history.sqlite"
            context = SimpleNamespace(context=SimpleNamespace(history_db_path=history_db_path))
            hooks = HistoryExportHooks()

            with patch("paper_research.agent.export_history_json_for_context") as export_history:
                asyncio.run(hooks.on_tool_end(context, object(), object(), "{}"))

            export_history.assert_called_once()


if __name__ == "__main__":
    unittest.main()
