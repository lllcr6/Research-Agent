from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable


@dataclass(frozen=True)
class LiveScenarioSpec:
    scenario_id: str
    title: str
    prompt: str
    min_claims: int = 1
    required_tool_calls: tuple[str, ...] = ()
    bibliography_path: Path | None = None
    description: str = ""


def default_live_scenarios() -> list[LiveScenarioSpec]:
    return [
        LiveScenarioSpec(
            scenario_id="ai_agents_grounding",
            title="Ground AI-agent citations",
            required_tool_calls=("search_arxiv",),
            prompt=(
                "Find exactly 2 recent arXiv papers about AI agents, preferably from 2024 or later. "
                "Return each paper on its own line as: "
                "title | authors | year | arXiv ID | URL."
            ),
            min_claims=2,
        ),
        LiveScenarioSpec(
            scenario_id="rag_grounding",
            title="Ground RAG citations",
            required_tool_calls=("search_arxiv",),
            prompt=(
                "Find exactly 3 recent arXiv papers about retrieval-augmented generation (RAG), preferably from 2024 or later. "
                "Return each paper on its own line as: "
                "title | authors | year | arXiv ID | URL."
            ),
            min_claims=3,
        ),
    ]
