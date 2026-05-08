from __future__ import annotations

import re
from pathlib import Path

from .arxiv import normalize_arxiv_id
from .models import Paper


def bibtex_escape(value: str) -> str:
    value = value.replace("\\", "\\textbackslash{}")
    value = value.replace("{", "\\{").replace("}", "\\}")
    value = value.replace("%", "\\%").replace("&", "\\&")
    value = value.replace("#", "\\#").replace("_", "\\_")
    value = value.replace("$", "\\$")
    return value


def format_authors(authors: list[str]) -> str:
    return " and ".join(bibtex_escape(author) for author in authors if author)


def existing_bib_arxiv_ids(bib_path: Path) -> set[str]:
    if not bib_path.exists():
        return set()
    text = bib_path.read_text(encoding="utf-8")
    ids = set()
    for match in re.finditer(r"(?:arxiv_id|eprint)\s*=\s*[{'\"]([^}\"]+)", text, flags=re.IGNORECASE):
        ids.add(normalize_arxiv_id(match.group(1)))
    for match in re.finditer(r"url\s*=\s*[{'\"](https?://arxiv\.org/abs/([^}\"]+))", text, flags=re.IGNORECASE):
        ids.add(normalize_arxiv_id(match.group(2)))
    return ids


def paper_to_bibtex(paper: Paper) -> str:
    fields: list[tuple[str, str]] = [
        ("title", bibtex_escape(paper.title)),
        ("author", format_authors(paper.authors)),
    ]
    if paper.year is not None:
        fields.append(("year", str(paper.year)))
    fields.extend(
        [
            ("archivePrefix", "arXiv"),
            ("eprint", bibtex_escape(paper.normalized_id)),
            ("primaryClass", bibtex_escape(paper.categories[0]) if paper.categories else ""),
            ("url", bibtex_escape(paper.abs_url)),
        ]
    )
    if paper.summary:
        fields.append(("abstract", bibtex_escape(paper.summary)))
    if paper.categories:
        fields.append(("keywords", bibtex_escape(", ".join(paper.categories))))

    rendered = [f"@misc{{{paper.bib_key},"]
    for key, value in fields:
        if not value:
            continue
        rendered.append(f"  {key} = {{{value}}},")
    rendered[-1] = rendered[-1].rstrip(",")
    rendered.append("}")
    return "\n".join(rendered)


def write_bibliography(path: Path, papers: list[Paper], *, append: bool = True) -> dict[str, object]:
    path.parent.mkdir(parents=True, exist_ok=True)
    existing_ids = existing_bib_arxiv_ids(path) if append else set()
    new_entries: list[str] = []
    written_ids: list[str] = []
    skipped_ids: list[str] = []
    for paper in papers:
        if paper.normalized_id in existing_ids or paper.normalized_id in written_ids:
            skipped_ids.append(paper.normalized_id)
            continue
        new_entries.append(paper_to_bibtex(paper))
        written_ids.append(paper.normalized_id)

    if not new_entries and path.exists():
        return {
            "path": str(path),
            "written_ids": [],
            "skipped_ids": skipped_ids,
            "entry_count": 0,
        }

    if append and path.exists():
        existing_text = path.read_text(encoding="utf-8").rstrip()
        separator = "\n\n" if existing_text else ""
        content = existing_text + separator + "\n\n".join(new_entries) + "\n"
    else:
        content = "\n\n".join(new_entries) + "\n"
    path.write_text(content, encoding="utf-8")
    return {
        "path": str(path),
        "written_ids": written_ids,
        "skipped_ids": skipped_ids,
        "entry_count": len(new_entries),
    }
