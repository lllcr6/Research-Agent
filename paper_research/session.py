from __future__ import annotations

import dataclasses
import json
from pathlib import Path
from typing import Any, Iterable

from .arxiv import normalize_arxiv_id
from .models import DownloadResult, Paper


@dataclasses.dataclass
class ResearchSession:
    selected_ids: list[str] = dataclasses.field(default_factory=list)
    pdf_dir: str | None = None
    last_results: list[Paper] = dataclasses.field(default_factory=list)
    paper_index: dict[str, Paper] = dataclasses.field(default_factory=dict)
    download_log: list[DownloadResult] = dataclasses.field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "selected_ids": self.selected_ids,
            "pdf_dir": self.pdf_dir,
            "last_results": [paper.to_dict() for paper in self.last_results],
            "paper_index": {key: value.to_dict() for key, value in self.paper_index.items()},
            "download_log": [item.to_dict() for item in self.download_log],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ResearchSession":
        session = cls()
        session.selected_ids = list(data.get("selected_ids", []))
        session.pdf_dir = data.get("pdf_dir")
        session.last_results = [
            Paper.from_dict(paper) for paper in data.get("last_results", [])
        ]
        session.paper_index = {
            key: Paper.from_dict(value) for key, value in data.get("paper_index", {}).items()
        }
        session.download_log = [
            DownloadResult(**item) for item in data.get("download_log", [])
        ]
        return session

    @classmethod
    def load(cls, path: Path | None) -> "ResearchSession":
        if path is None or not path.exists():
            return cls()
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def save(self, path: Path | None) -> None:
        if path is None:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2, sort_keys=True), encoding="utf-8")

    def index_papers(self, papers: Iterable[Paper]) -> None:
        for paper in papers:
            self.paper_index[paper.normalized_id] = paper
            self.paper_index[paper.arxiv_id] = paper

    def resolve_papers(self, ids: Iterable[str]) -> list[Paper]:
        resolved: list[Paper] = []
        seen: set[str] = set()
        for raw_id in ids:
            normalized = normalize_arxiv_id(raw_id)
            paper = self.paper_index.get(normalized) or self.paper_index.get(raw_id)
            if paper and paper.normalized_id not in seen:
                resolved.append(paper)
                seen.add(paper.normalized_id)
        return resolved

    def selected_papers(self) -> list[Paper]:
        return self.resolve_papers(self.selected_ids)

    def remove_selected_paper(self, arxiv_id: str) -> bool:
        normalized = normalize_arxiv_id(arxiv_id)
        updated_ids = [selected_id for selected_id in self.selected_ids if normalize_arxiv_id(selected_id) != normalized]
        removed = len(updated_ids) != len(self.selected_ids)
        self.selected_ids = updated_ids
        return removed
