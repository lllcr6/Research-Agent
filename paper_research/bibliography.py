from __future__ import annotations

import re
from pathlib import Path

from .arxiv import normalize_arxiv_id
from .models import Paper


ARXIV_ID_FIELD_PATTERN = re.compile(r"(?:arxiv_id|eprint)\s*=\s*[{'\"]([^}\"]+)", flags=re.IGNORECASE)
ARXIV_URL_FIELD_PATTERN = re.compile(
    r"url\s*=\s*[{'\"](https?://arxiv\.org/abs/([^}\"]+))", flags=re.IGNORECASE
)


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
    return _extract_arxiv_ids_from_bibtex_text(text)


def _extract_arxiv_ids_from_bibtex_text(text: str) -> set[str]:
    ids = set()
    for match in ARXIV_ID_FIELD_PATTERN.finditer(text):
        ids.add(normalize_arxiv_id(match.group(1)))
    for match in ARXIV_URL_FIELD_PATTERN.finditer(text):
        ids.add(normalize_arxiv_id(match.group(2)))
    return ids


def _split_bibtex_entries(text: str) -> list[str]:
    entries: list[str] = []
    i = 0
    length = len(text)
    while i < length:
        start = text.find("@", i)
        if start == -1:
            break

        brace_index = -1
        opener = ""
        for j in range(start, length):
            char = text[j]
            if char in "{(":
                brace_index = j
                opener = char
                break
            if char == "\n":
                continue
        if brace_index == -1:
            break

        closer = "}" if opener == "{" else ")"
        depth = 0
        end = brace_index
        while end < length:
            char = text[end]
            if char == opener:
                depth += 1
            elif char == closer:
                depth -= 1
                if depth == 0:
                    end += 1
                    break
            end += 1
        else:
            end = length

        entries.append(text[start:end].strip())
        i = end
    return [entry for entry in entries if entry]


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
        fields.append(("categories", bibtex_escape(", ".join(paper.categories))))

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


def remove_bibliography_entry(path: Path, arxiv_id: str) -> dict[str, object]:
    normalized = normalize_arxiv_id(arxiv_id)
    if not path.exists():
        return {
            "path": str(path),
            "removed_ids": [],
            "entry_count": 0,
        }

    text = path.read_text(encoding="utf-8")
    entries = _split_bibtex_entries(text)
    kept_entries: list[str] = []
    removed_ids: list[str] = []

    for entry in entries:
        entry_ids = _extract_arxiv_ids_from_bibtex_text(entry)
        if normalized in entry_ids:
            removed_ids.append(normalized)
            continue
        kept_entries.append(entry)

    if not removed_ids:
        return {
            "path": str(path),
            "removed_ids": [],
            "entry_count": 0,
        }

    content = "\n\n".join(kept_entries)
    if content:
        content += "\n"
    path.write_text(content, encoding="utf-8")
    return {
        "path": str(path),
        "removed_ids": removed_ids,
        "entry_count": len(removed_ids),
    }
