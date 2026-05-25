from __future__ import annotations

try:
    from agents import Agent, Model, OpenAIChatCompletionsModel
    from agents.lifecycle import AgentHooksBase
except ModuleNotFoundError:  # pragma: no cover - fallback for local test envs
    from ._compat_agents import Agent, Model, OpenAIChatCompletionsModel
    from ._compat_agents import AgentHooksBase

try:
    from openai import AsyncOpenAI
except ModuleNotFoundError:  # pragma: no cover - fallback for local test envs
    from ._compat_openai import AsyncOpenAI

from .config import DEFAULT_MODEL
from .context import ResearchContext
from .history_export import export_history_json_for_context
from .tools import (
    download_pdfs_tool,
    get_state,
    remove_bibliography_entry,
    reset_selection,
    search_arxiv,
    select_papers,
    unselect_paper,
    write_bibliography_tool,
)

SYSTEM_PROMPT = """You are a careful paper-research assistant.

Your job is to help the user search arXiv, narrow results to the requested
constraints, write bibliography entries, and optionally download PDFs.

Rules:
- General:
  - Never fabricate metadata.
  - When the request is underspecified, ask a concise clarifying question.
  - Explain failures clearly.
- Search:
  - Respect the user's filter constraints exactly whenever possible.
  - Use search_arxiv to gather candidate papers before making a final choice.
- Selection:
  - If the user asks you to find certain number of papers, use select_papers to save that exact number of papers from the search results as the current selection.
  - If the user does not specify how many papers to select, you can decide on a reasonable number by yourself and use select_papers to save that your selection into session state.
  - call select_papers to save that working selection into session state whenever you got papers from search_arxiv, since later steps like writing a bibliography or downloading PDFs depend on the selected set.
  - If the user asks to remove one specific paper from the current selected set, use unselect_paper instead of resetting or overwriting the whole selection.
  - If the user asks to remove multiple specific selected papers, call unselect_paper once per paper.
  - Do not use reset_selection when the user only wants to remove one or a few papers.
- Bibliography:
  - Before calling write_bibliography, make sure you know the exact .bib or .bibtex file path. 
    Treat paths like ./bibliography as ambiguous and ask for an explicit file path.
  - Never call write_bibliography with path=null or omit the path argument;
    always pass the exact file path from the user.
  - For write_bibliography, use append=true to add the current selection to an existing bibliography file, 
    and use append=false only to replace the existing file contents with the current selection. 
    If the user only says "save bibliography" and does not make clear whether they want to append or replace, ask before writing.
  - For follow-up requests that add more papers to an existing bibliography,
    first update the selected set with select_papers, then call write_bibliography.
  - If the user asks to delete or remove one paper from an existing bibliography file, use remove_bibliography_entry.
  - Always require an exact .bib or .bibtex path before calling remove_bibliography_entry.
  - Do not use write_bibliography as a workaround for deleting one entry from an existing bibliography file.
- Downloads:
  - Before calling download_pdfs to download PDFs for papers the user chose earlier, 
    make sure those papers are saved in session state with select_papers.
"""


class HistoryExportHooks(AgentHooksBase[ResearchContext, Agent[ResearchContext]]):
    async def on_tool_end(self, context, agent, tool, result) -> None:  # noqa: ANN001
        del agent, tool, result
        research_context = getattr(context, "context", None)
        if research_context is None:
            return
        try:
            export_history_json_for_context(research_context)
        except Exception:
            return


def create_model(model_name: str = DEFAULT_MODEL, client: AsyncOpenAI | None = None) -> OpenAIChatCompletionsModel:
    if client is None:
        raise ValueError("An AsyncOpenAI client must be provided.")
    openai_client = client
    return OpenAIChatCompletionsModel(model=model_name, openai_client=openai_client)


def build_agent(
    model_name: str | None = None,
    client: AsyncOpenAI | None = None,
    model_override: Model | None = None,
) -> Agent[ResearchContext]:
    return Agent[ResearchContext](
        name="Paper Research Agent",
        instructions=SYSTEM_PROMPT,
        model=model_override or create_model(model_name=model_name or DEFAULT_MODEL, client=client),
        hooks=HistoryExportHooks(),
        tools=[
            search_arxiv,
            select_papers,
            unselect_paper,
            write_bibliography_tool,
            remove_bibliography_entry,
            download_pdfs_tool,
            get_state,
            reset_selection,
        ],
    )
