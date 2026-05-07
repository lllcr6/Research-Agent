from __future__ import annotations

import dataclasses
import datetime as dt
import re
from typing import Any


def normalize_arxiv_id(arxiv_id: str) -> str:
    arxiv_id = arxiv_id.strip()
    arxiv_id = re.sub(r"^https?://arxiv\.org/(abs|pdf)/", "", arxiv_id)
    arxiv_id = arxiv_id.replace(".pdf", "")
    arxiv_id = arxiv_id.replace("/pdf/", "")
    arxiv_id = re.sub(r"v\d+$", "", arxiv_id)
    return arxiv_id


def extract_year(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return dt.date.fromisoformat(value[:10]).year
    except ValueError:
        return None


@dataclasses.dataclass
class Paper:
    arxiv_id: str
    title: str
    authors: list[str]
    published: str | None
    updated: str | None
    summary: str | None
    categories: list[str]
    abs_url: str
    pdf_url: str | None

    @property
    def year(self) -> int | None:
        return extract_year(self.published)

    @property
    def normalized_id(self) -> str:
        return normalize_arxiv_id(self.arxiv_id)

    @property
    def bib_key(self) -> str:
        safe_id = re.sub(r"[^A-Za-z0-9_]+", "_", self.normalized_id)
        return f"arxiv_{safe_id}"

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Paper":
        return cls(**data)


@dataclasses.dataclass
class DownloadResult:
    arxiv_id: str
    status: str
    path: str | None = None
    reason: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return dataclasses.asdict(self)
