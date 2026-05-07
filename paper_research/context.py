from __future__ import annotations

import dataclasses
from pathlib import Path

from .session import ResearchSession


@dataclasses.dataclass
class ResearchContext:
    session: ResearchSession
    state_path: Path | None
    history_db_path: Path | None
    history_session_id: str
    default_bibliography_path: Path | None = None
    default_pdf_dir: Path | None = None
    download_pdfs_default: bool = False

    def save(self) -> None:
        self.session.save(self.state_path)

    def resolve_bibliography_path(self, raw_path: str | None) -> Path:
        if raw_path:
            return Path(raw_path).expanduser()
        if self.session.bibliography_path:
            return Path(self.session.bibliography_path)
        if self.default_bibliography_path is not None:
            return self.default_bibliography_path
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

