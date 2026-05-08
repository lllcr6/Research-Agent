from __future__ import annotations

from typing import Any

from agents import RunContextWrapper, function_tool

from .arxiv import arxiv_query, format_paper_summary
from .bibliography import write_bibliography as write_bibtex_file
from .context import ResearchContext
from .downloads import download_pdfs


@function_tool
def search_arxiv(
    ctx: RunContextWrapper[ResearchContext],
    query: str,
    max_results: int = 10,
    keywords: list[str] | None = None,
    categories: list[str] | None = None,
    year_min: int | None = None,
    year_max: int | None = None,
    recent_years: int | None = None,
    sort_by: str = "relevance",
) -> dict[str, Any]:
    """Search arXiv for candidate papers and store the results in session state.

    Use this when the user asks you to find papers matching a topic, year range,
    category, or keyword constraint. This updates the session's `last_results`
    and paper index, but it does not mark any papers as selected yet.

    After you identify which returned papers should be kept for follow-up work
    such as bibliography writing or PDF downloads, call `select_papers` to save
    those choices explicitly.
    """

    papers = arxiv_query(
        query,
        max_results=max_results,
        keywords=keywords,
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
    """

    papers = ctx.context.session.resolve_papers(arxiv_ids)
    ctx.context.session.selected_ids = [paper.normalized_id for paper in papers]
    ctx.context.save()
    return {
        "selected_ids": ctx.context.session.selected_ids,
        "selected_papers": [paper.to_dict() for paper in ctx.context.session.selected_papers()],
    }


@function_tool(name_override="set_bibliography_path")
def set_bibliography_path(
    ctx: RunContextWrapper[ResearchContext],
    path: str,
) -> dict[str, Any]:
    """Store the exact bibliography file path for later writes in this session.

    Use this when the user has provided an explicit `.bib` or `.bibtex` file
    path and you plan to write a bibliography now or in a follow-up turn. This
    updates session state only; it does not write any file by itself.

    Do not call this with an ambiguous directory-like path such as
    `./bibliography`. Ask the user for a concrete file path first.
    """

    resolved = ctx.context.normalize_bibliography_path(path)
    ctx.context.session.bibliography_path = str(resolved)
    ctx.context.save()
    return {"bibliography_path": ctx.context.session.bibliography_path}


@function_tool(name_override="write_bibliography", needs_approval=True)
def write_bibliography_tool(
    ctx: RunContextWrapper[ResearchContext],
    path: str,
    append: bool = True,
    download_pdfs: bool | None = None,
) -> dict[str, Any]:
    """Write the currently selected papers to the exact `.bib`/`.bibtex` path.

    Use this only after the relevant papers have already been saved with
    `select_papers`, and only when you know the exact bibliography file path
    from the user or from a prior `set_bibliography_path` call.

    This tool performs the file write and may also trigger PDF downloads when
    requested. Never pass null for path. Never pass an ambiguous path. If the
    user has not given a concrete `.bib` or `.bibtex` file path yet, ask for
    clarification first.
    """

    if not path:
        raise ValueError(
            "write_bibliography requires an explicit .bib or .bibtex file path. "
            "Call set_bibliography_path first or pass the exact user-provided path."
        )
    bibliography_path = ctx.context.normalize_bibliography_path(path)
    papers = ctx.context.session.selected_papers()
    if not papers:
        raise ValueError("No papers are currently selected.")

    download_flag = (
        ctx.context.download_pdfs_default
        if download_pdfs is None
        else download_pdfs
    )
    if download_pdfs is None and ctx.context.session.download_pdfs:
        download_flag = True

    write_result = write_bibtex_file(bibliography_path, papers, append=append)
    ctx.context.session.bibliography_path = str(bibliography_path)
    ctx.context.session.download_pdfs = bool(download_flag)
    download_result: list[dict[str, Any]] = []
    if download_flag:
        pdf_dir = ctx.context.resolve_pdf_dir(None, reference_bib_path=bibliography_path)
        ctx.context.session.pdf_dir = str(pdf_dir)
        results = download_pdfs(papers, pdf_dir)
        ctx.context.session.download_log.extend(results)
        download_result = [result.to_dict() for result in results]
    ctx.context.save()
    return {
        "bibliography": write_result,
        "downloads": download_result,
        "selected_ids": ctx.context.session.selected_ids,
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
        "bibliography_path": ctx.context.session.bibliography_path,
        "pdf_dir": ctx.context.session.pdf_dir,
        "download_pdfs": ctx.context.session.download_pdfs,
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
