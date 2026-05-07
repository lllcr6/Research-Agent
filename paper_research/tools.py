from __future__ import annotations

from typing import Any

from agents import RunContextWrapper, function_tool

from .arxiv import arxiv_query, format_paper_summary, normalize_arxiv_id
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
    """Search arXiv and store the filtered results in the current session."""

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
    mode: str = "append",
) -> dict[str, Any]:
    """Select papers from the session's known paper index by arXiv ID."""

    papers = ctx.context.session.resolve_papers(arxiv_ids)
    if mode == "replace":
        ctx.context.session.selected_ids = [paper.normalized_id for paper in papers]
    else:
        merged = list(ctx.context.session.selected_ids)
        existing = {normalize_arxiv_id(item) for item in merged}
        for paper in papers:
            if paper.normalized_id not in existing:
                merged.append(paper.normalized_id)
                existing.add(paper.normalized_id)
        ctx.context.session.selected_ids = merged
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
    """Set the bibliography output path for the current session."""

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
    """Write the selected papers to BibTeX at the exact user-provided .bib or .bibtex file path.

    Always pass the explicit file path from the user or from a prior set_bibliography_path call.
    Never pass null for path.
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
    """Download PDFs for the selected papers or explicit arXiv IDs."""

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
    """Inspect the current session state."""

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
    """Clear the selected-paper list."""

    ctx.context.session.selected_ids = []
    ctx.context.save()
    return {"selected_ids": []}
