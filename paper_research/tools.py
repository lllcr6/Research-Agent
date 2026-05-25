from __future__ import annotations

from typing import Any

try:
    from agents import RunContextWrapper, function_tool
except ModuleNotFoundError:  # pragma: no cover - fallback for local test envs
    from ._compat_agents import RunContextWrapper, function_tool

from .arxiv import ArxivSortMode, arxiv_query, format_paper_summary
from .bibliography import remove_bibliography_entry as remove_bibtex_entry
from .bibliography import write_bibliography as write_bibtex_file
from .context import ResearchContext
from .downloads import download_pdfs


@function_tool
def search_arxiv(
    ctx: RunContextWrapper[ResearchContext],
    query: str,
    max_results: int = 10,
    categories: list[str] | str | None = None,
    year_min: int | None = None,
    year_max: int | None = None,
    recent_years: int | None = None,
    sort_by: ArxivSortMode = "relevance",
) -> dict[str, Any]:
    """Search arXiv for candidate papers and store the results in session state.

    Use this when the user asks you to find papers matching a topic, year range,
    or category constraint. This updates the session's `last_results`
    and paper index, but it does not mark any papers as selected yet.

    After you identify which returned papers should be kept for follow-up work
    such as bibliography writing or PDF downloads, call `select_papers` to save
    those choices explicitly.

    Parameters:
    - query: Main search string sent to arXiv.
    - max_results: Maximum number of papers to return.
    - categories: Optional, use arXiv category codes only, e.g. cs.AI, cs.CL, cs.LG, cs.MA. Omit it if not sure. You can pass one code or a list.
      Do NOT use natural-language categories such as "artificial intelligence", "machine learning", "computer science", or "arXiv".
    - year_min: Optional lower publication year. Omit it unless specified.
    - year_max: Optional upper publication year. Backend will use the current year so you can omit it unless specified.
    - recent_years: Optional number of recent years. Use only if user asks for recent papers.
    - sort_by: One of "relevance" or "recent".
    """

    papers = arxiv_query(
        query,
        max_results=max_results,
        categories=categories,
        year_min=year_min,
        year_max=year_max,
        recent_years=recent_years,
        sort_by=sort_by,
    )
    ctx.context.session.last_results = papers
    ctx.context.session.index_papers(papers)
    ctx.context.save()
    return {
        "count": len(papers),
        "papers": [paper.to_dict() for paper in papers],
        "summaries": [format_paper_summary(paper) for paper in papers],
    }


@function_tool
def select_papers(
    ctx: RunContextWrapper[ResearchContext],
    arxiv_ids: list[str],
) -> dict[str, Any]:
    """Save chosen papers into the session's selected-paper list by arXiv ID.

    Use this after `search_arxiv` once you have decided which papers satisfy the
    user's request. This is the tool that turns search results into the current
    working selection for later steps.

    Follow-up tools such as `write_bibliography` and `download_pdfs` depend on
    this selected-paper state. Call this when you want the current working set
    of selected papers to match the provided arXiv IDs exactly.

    Parameters:
    - `arxiv_ids`: IDs chosen from the current search results or earlier indexed papers.
    """

    papers = ctx.context.session.resolve_papers(arxiv_ids)
    ctx.context.session.selected_ids = [paper.normalized_id for paper in papers]
    ctx.context.save()
    return {
        "selected_ids": ctx.context.session.selected_ids,
        "selected_papers": [paper.to_dict() for paper in ctx.context.session.selected_papers()],
    }


@function_tool(needs_approval=True)
def unselect_paper(
    ctx: RunContextWrapper[ResearchContext],
    arxiv_id: str,
) -> dict[str, Any]:
    """Remove one paper from the current selected-paper list by arXiv ID.

    Use this when the user explicitly asks to remove, unselect, or cancel one
    previously selected paper without replacing the whole current selection.

    This tool changes session state and therefore requires approval.

    Parameters:
    - `arxiv_id`: The arXiv ID of the paper to remove from the current selection.
    """

    removed = ctx.context.session.remove_selected_paper(arxiv_id)
    ctx.context.save()
    return {
        "status": "removed" if removed else "not_found",
        "arxiv_id": arxiv_id,
        "selected_ids": ctx.context.session.selected_ids,
        "selected_papers": [paper.to_dict() for paper in ctx.context.session.selected_papers()],
    }


@function_tool(name_override="write_bibliography", needs_approval=True)
def write_bibliography_tool(
    ctx: RunContextWrapper[ResearchContext],
    path: str,
    append: bool = True,
) -> dict[str, Any]:
    """Write the currently selected papers to the exact `.bib`/`.bibtex` path.

    Use this only after the relevant papers have already been saved with
    `select_papers`, and only when you know the exact bibliography file path
    from the user.

    This tool only writes the bibliography file.
    Never pass null for path. Never pass an ambiguous path.
    If the user has not given a concrete `.bib` or `.bibtex` file path yet,
    ask for clarification first.

    Parameters:
    - `path`: Exact `.bib` or `.bibtex` file to write.
    - `append`: `True` to add to the existing file, `False` to replace it.
    """

    if not path:
        raise ValueError(
            "write_bibliography requires an explicit .bib or .bibtex file path. "
            "Pass the exact user-provided path."
        )
    bibliography_path = ctx.context.normalize_bibliography_path(path)
    papers = ctx.context.session.selected_papers()
    if not papers:
        raise ValueError("No papers are currently selected.")

    write_result = write_bibtex_file(bibliography_path, papers, append=append)
    ctx.context.save()
    return {
        "bibliography": write_result,
        "selected_ids": ctx.context.session.selected_ids,
    }


@function_tool(needs_approval=True)
def remove_bibliography_entry(
    ctx: RunContextWrapper[ResearchContext],
    path: str,
    arxiv_id: str,
) -> dict[str, Any]:
    """Remove one paper entry from a bibliography file by arXiv ID.

    Use this when the user explicitly asks to delete one paper from an existing
    `.bib` or `.bibtex` file.

    This tool changes a bibliography file on disk and therefore requires approval.

    Parameters:
    - `path`: Exact `.bib` or `.bibtex` file to modify.
    - `arxiv_id`: The arXiv ID of the paper entry to remove.
    """

    if not path:
        raise ValueError(
            "remove_bibliography_entry requires an explicit .bib or .bibtex file path. "
            "Pass the exact user-provided path."
        )
    bibliography_path = ctx.context.normalize_bibliography_path(path)
    remove_result = remove_bibtex_entry(bibliography_path, arxiv_id)
    return {
        "status": "removed" if remove_result["removed_ids"] else "not_found",
        "path": remove_result["path"],
        "arxiv_id": arxiv_id,
        "removed_ids": remove_result["removed_ids"],
    }


@function_tool(name_override="download_pdfs")
def download_pdfs_tool(
    ctx: RunContextWrapper[ResearchContext],
    arxiv_ids: list[str] | None = None,
    directory: str | None = None,
) -> dict[str, Any]:
    """Download PDFs for explicit arXiv IDs or for the current selected papers.

    Use this when the user asks to save PDFs locally. If `arxiv_ids` is omitted,
    this downloads the papers currently stored by `select_papers`. If the user
    names specific papers to download, pass those IDs explicitly.

    This tool updates the session's PDF directory and download log. Prefer using
    the current selected-paper state for follow-up download requests so that the
    workflow stays consistent across turns.

    Parameters:
    - `arxiv_ids`: Optional explicit IDs. Omit to download the current selection.
    - `directory`: Optional target directory for downloaded PDFs.
    """

    papers = (
        ctx.context.session.resolve_papers(arxiv_ids) if arxiv_ids else ctx.context.session.selected_papers()
    )
    if not papers:
        raise ValueError("No papers available for download.")
    pdf_dir = ctx.context.resolve_pdf_dir(directory)
    ctx.context.session.pdf_dir = str(pdf_dir)
    results = download_pdfs(papers, pdf_dir)
    ctx.context.session.download_log.extend(results)
    ctx.context.save()
    return {"downloads": [result.to_dict() for result in results], "directory": str(pdf_dir)}


@function_tool
def get_state(ctx: RunContextWrapper[ResearchContext]) -> dict[str, Any]:
    """Inspect the current session state for debugging or follow-up planning.

    Use this if you need to check what papers are currently selected, what the
    last search returned, or whether a bibliography path / PDF directory has
    already been established in this session.
    """

    return {
        "session_id": ctx.context.session_id,
        "selected_ids": ctx.context.session.selected_ids,
        "pdf_dir": ctx.context.session.pdf_dir,
        "selected_papers": [paper.to_dict() for paper in ctx.context.session.selected_papers()],
        "last_results": [paper.to_dict() for paper in ctx.context.session.last_results],
    }


@function_tool
def reset_selection(ctx: RunContextWrapper[ResearchContext]) -> dict[str, Any]:
    """Clear the current selected-paper list in session state.

    Use this only when the user clearly wants to throw away the existing paper
    selection and start over. Do not use it for ordinary follow-up requests that
    add to or refine the current set of selected papers.
    """

    ctx.context.session.selected_ids = []
    ctx.context.save()
    return {"selected_ids": []}
