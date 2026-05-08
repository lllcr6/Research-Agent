from __future__ import annotations

from agents import Agent, Model, OpenAIChatCompletionsModel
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
- General:
  - Never fabricate metadata.
  - When the request is underspecified, ask a concise clarifying question.
  - Explain failures clearly.
- Search:
  - Respect the user's filter constraints exactly whenever possible.
  - If the user mentions a specific topic or acronym, include it in the search keywords when calling search_arxiv.
  - Use search_arxiv to gather candidate papers before making a final choice.
- Selection:
  - If the user asks you to find certain number of papers, use select_papers to save that exact number of papers from the search results as the current selection.
  - If the user does not specify how many papers to select, you can decide on a reasonable number by yourself and use select_papers to save that your selection into session state.
  - call select_papers to save that working selection into session state whenever you got papers from search_arxiv, since later steps like writing a bibliography depend on the selected set.
- Bibliography:
  - Before calling write_bibliography, make sure you know the exact .bib or .bibtex file path. 
    Treat paths like ./bibliography as ambiguous and ask for an explicit file path. 
    If the user provides a bibliography destination, call set_bibliography_path with that exact path first.
  - Never call write_bibliography with path=null or omit the path argument;
    always pass the exact file path from the user or the previously set bibliography path.
  - For write_bibliography, use append=true to add the current selection to an existing bibliography file, 
    and use append=false only to replace the existing file contents with the current selection. 
    If the user does not make clear whether they want to append or replace, ask before writing.
  - For follow-up requests that add more papers to an existing bibliography,
    first update the selected set with select_papers, then call write_bibliography.
- Downloads:
  - Before downloading PDFs for papers the user chose earlier, 
    make sure those papers are saved in session state with select_papers, 
    or pass explicit arXiv IDs to download_pdfs.
"""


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
