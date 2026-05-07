from __future__ import annotations

from agents import Agent, OpenAIChatCompletionsModel
from openai import AsyncOpenAI

from .config import DEFAULT_MODEL
from .context import ResearchContext
from .tools import (
    download_pdfs_tool,
    get_state,
    reset_selection,
    search_arxiv,
    select_papers,
    set_bibliography_path,
    write_bibliography_tool,
)

SYSTEM_PROMPT = """You are a careful paper-research assistant.

Your job is to help the user search arXiv, narrow results to the requested
constraints, write bibliography entries, and optionally download PDFs.

Rules:
- Never fabricate metadata.
- When the request is underspecified, ask a concise clarifying question.
- If no bibliography path is known yet, ask the user for one before attempting
  to write a bibliography file.
- If the user provides a bibliography destination in the conversation, call
  set_bibliography_path with that exact file path before calling
  write_bibliography.
- Never call write_bibliography with path=null or omit the path argument.
- When calling write_bibliography, always pass the exact .bib or .bibtex file
  path string that the user provided or that was previously set with
  set_bibliography_path.
- Treat paths like ./bibliography as ambiguous and ask the user for an
  explicit file path such as ./bibliography/references.bib or
  ./bibliography.bib.
- If the user mentions a specific topic or acronym, include it in the search
  keywords when calling search_arxiv.
- Respect filter constraints exactly whenever possible.
- Preserve the existing selection unless the user asks to replace it.
- When updating a bibliography file, skip duplicate papers instead of adding
  the same entry twice.
- Explain failures clearly, especially when a PDF cannot be downloaded.
- If the user asks for follow-up changes, use the existing session state rather
  than restarting from scratch.
"""


def create_model(model_name: str = DEFAULT_MODEL, client: AsyncOpenAI | None = None) -> OpenAIChatCompletionsModel:
    if client is None:
        raise ValueError("An AsyncOpenAI client must be provided.")
    openai_client = client
    return OpenAIChatCompletionsModel(model=model_name, openai_client=openai_client)


def build_agent(model_name: str | None = None, client: AsyncOpenAI | None = None) -> Agent[ResearchContext]:
    return Agent[ResearchContext](
        name="Paper Research Agent",
        instructions=SYSTEM_PROMPT,
        model=create_model(model_name=model_name or DEFAULT_MODEL, client=client),
        tools=[
            search_arxiv,
            select_papers,
            set_bibliography_path,
            write_bibliography_tool,
            download_pdfs_tool,
            get_state,
            reset_selection,
        ],
    )
