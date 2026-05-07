from __future__ import annotations

import dataclasses
from pathlib import Path

from .session import ResearchSession

VALID_BIBLIOGRAPHY_SUFFIXES = {".bib", ".bibtex"}


@dataclasses.dataclass
class ResearchContext:
    session_id: str
    session: ResearchSession
    state_path: Path | None
    history_db_path: Path | None
    history_session_id: str
    default_bibliography_path: Path | None = None
    default_pdf_dir: Path | None = None
    download_pdfs_default: bool = False

    def save(self) -> None:
        self.session.save(self.state_path)

    def normalize_bibliography_path(self, raw_path: str | Path) -> Path:
        path = Path(raw_path).expanduser()
        suffix = path.suffix.lower()
        if suffix in VALID_BIBLIOGRAPHY_SUFFIXES:
            return path
        if path.exists() and path.is_dir():
            raise ValueError(
                "Bibliography path points to a directory. Provide a file path ending in .bib or .bibtex, "
                "for example ./bibliography/references.bib."
            )
        raise ValueError(
            "Bibliography path is ambiguous. Provide a file path ending in .bib or .bibtex, "
            "for example ./bibliography/references.bib."
        )

    def resolve_bibliography_path(self, raw_path: str | None) -> Path:
        if raw_path:
            return self.normalize_bibliography_path(raw_path)
        if self.session.bibliography_path:
            return self.normalize_bibliography_path(self.session.bibliography_path)
        if self.default_bibliography_path is not None:
            return self.normalize_bibliography_path(self.default_bibliography_path)
        raise ValueError(
            "No bibliography path is set. Ask the user for a destination path or set one with set_bibliography_path."
        )

    def resolve_pdf_dir(self, raw_path: str | None, *, reference_bib_path: Path | None = None) -> Path:
        if raw_path:
            return Path(raw_path).expanduser()
        if self.session.pdf_dir:
            return Path(self.session.pdf_dir)
        if self.default_pdf_dir is not None:
            return self.default_pdf_dir
        if reference_bib_path is not None:
            return reference_bib_path.parent / "pdfs"
        if self.default_bibliography_path is not None:
            return self.default_bibliography_path.parent / "pdfs"
        raise ValueError("No PDF directory is set.")
