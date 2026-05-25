from __future__ import annotations

from pathlib import Path

try:
    import requests
except ModuleNotFoundError:  # pragma: no cover - fallback for local test envs
    class _RequestsFallback:
        Timeout = OSError
        HTTPError = OSError
        RequestException = OSError

        def get(self, *args, **kwargs):  # noqa: ANN001, ARG002
            raise ModuleNotFoundError("The requests package is required for PDF downloads.")

    requests = _RequestsFallback()  # type: ignore[assignment]

from .models import DownloadResult, Paper


def download_pdf(paper: Paper, directory: Path) -> DownloadResult:
    directory.mkdir(parents=True, exist_ok=True)
    pdf_url = paper.pdf_url
    if not pdf_url:
        return DownloadResult(
            arxiv_id=paper.normalized_id,
            status="failed",
            reason="no PDF URL available",
        )

    file_path = directory / f"{paper.normalized_id.replace('/', '_')}.pdf"
    try:
        response = requests.get(
            pdf_url,
            timeout=60,
            stream=True,
            headers={"User-Agent": "paper-research-agent/1.0"},
        )
        response.raise_for_status()
        with file_path.open("wb") as handle:
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    handle.write(chunk)
    except requests.Timeout:
        return DownloadResult(
            arxiv_id=paper.normalized_id,
            status="failed",
            reason="timeout while downloading PDF",
        )
    except requests.HTTPError as exc:
        return DownloadResult(
            arxiv_id=paper.normalized_id,
            status="failed",
            reason=f"HTTP error while downloading PDF: {exc}",
        )
    except OSError as exc:
        return DownloadResult(
            arxiv_id=paper.normalized_id,
            status="failed",
            reason=f"filesystem write failure: {exc}",
        )
    except requests.RequestException as exc:
        return DownloadResult(
            arxiv_id=paper.normalized_id,
            status="failed",
            reason=f"network error while downloading PDF: {exc}",
        )

    return DownloadResult(
        arxiv_id=paper.normalized_id,
        status="ok",
        path=str(file_path),
    )


def download_pdfs(papers: list[Paper], directory: Path) -> list[DownloadResult]:
    return [download_pdf(paper, directory) for paper in papers]
