from __future__ import annotations

import dataclasses
import time
import re
from pathlib import Path
from typing import Iterable

import requests

from paper_research.arxiv import ARXIV_API_URL, normalize_arxiv_id, parse_arxiv_feed
from paper_research.models import Paper


@dataclasses.dataclass(frozen=True)
class PaperClaim:
    title: str | None
    authors: list[str]
    year: int | None
    arxiv_id: str | None
    url: str | None
    source: str


_CLAIM_SPLIT_RE = re.compile(r"\s*\|\s*")
_BIB_FIELD_RE = re.compile(r"^\s*([A-Za-z]+)\s*=\s*\{(.*)\},?\s*$")
_ARXIV_URL_RE = re.compile(r"https?://arxiv\.org/(?:abs|pdf)/([^\s\]>)]+)", re.I)
_ARXIV_ID_RE = re.compile(r"\b\d{4}\.\d{4,5}(?:v\d+)?\b")
_DASH_TRANSLATION = str.maketrans({
    "\u2010": "-",
    "\u2011": "-",
    "\u2012": "-",
    "\u2013": "-",
    "\u2014": "-",
    "\u2212": "-",
})
_SPACE_TRANSLATION = str.maketrans({
    "\u00a0": " ",
    "\u2007": " ",
    "\u2009": " ",
    "\u202f": " ",
})


def _normalize_title(value: str) -> str:
    value = value.translate(_DASH_TRANSLATION).translate(_SPACE_TRANSLATION)
    value = re.sub(r"\s+", " ", value).strip().lower()
    return value


def _normalize_author(value: str) -> str:
    value = value.translate(_DASH_TRANSLATION).translate(_SPACE_TRANSLATION)
    value = re.sub(r"\s+", " ", value).strip().lower()
    return value


def fetch_arxiv_metadata(arxiv_ids: Iterable[str], *, retries: int = 3) -> dict[str, Paper]:
    ids = [normalize_arxiv_id(arxiv_id) for arxiv_id in arxiv_ids if arxiv_id]
    if not ids:
        return {}
    delay = 1.0
    last_error: Exception | None = None
    for attempt in range(retries):
        try:
            response = requests.get(
                ARXIV_API_URL,
                params={"id_list": ",".join(ids), "start": 0, "max_results": len(ids)},
                timeout=30,
                headers={"User-Agent": "paper-research-live-evaluator/1.0"},
            )
            response.raise_for_status()
            papers = parse_arxiv_feed(response.text)
            return {paper.normalized_id: paper for paper in papers}
        except requests.HTTPError as exc:
            last_error = exc
            status = getattr(exc.response, "status_code", None)
            if status != 429 or attempt == retries - 1:
                break
        except requests.RequestException as exc:
            last_error = exc
            if attempt == retries - 1:
                break
        time.sleep(delay)
        delay *= 2
    if last_error is not None:
        return {}
    return {}


def url_is_accessible(url: str, *, timeout: int = 20) -> tuple[bool, str | None]:
    try:
        response = requests.get(
            url,
            stream=True,
            timeout=timeout,
            allow_redirects=True,
            headers={"User-Agent": "paper-research-live-evaluator/1.0"},
        )
        try:
            status = response.status_code
            if 200 <= status < 400:
                return True, None
            return False, f"URL returned HTTP {status}"
        finally:
            response.close()
    except requests.RequestException as exc:
        return False, str(exc)


def extract_arxiv_ids(text: str) -> list[str]:
    ids: list[str] = []
    for match in _ARXIV_URL_RE.finditer(text):
        ids.append(normalize_arxiv_id(match.group(1)))
    for match in _ARXIV_ID_RE.finditer(text):
        ids.append(normalize_arxiv_id(match.group(0)))
    deduped: list[str] = []
    seen: set[str] = set()
    for arxiv_id in ids:
        if arxiv_id not in seen:
            deduped.append(arxiv_id)
            seen.add(arxiv_id)
    return deduped


def _parse_claim_line(line: str) -> PaperClaim | None:
    if "|" not in line:
        return None
    parts = [part.strip(" -*\t") for part in _CLAIM_SPLIT_RE.split(line.lstrip("-*• ").strip())]
    if len(parts) < 5:
        return None
    title = parts[0] or None
    authors = [author.strip() for author in re.split(r"\s+and\s+|,\s*", parts[1]) if author.strip()]
    year = int(parts[2]) if parts[2].isdigit() else None
    arxiv_id = normalize_arxiv_id(parts[3]) if parts[3] else None
    url = parts[4] or None
    return PaperClaim(title=title, authors=authors, year=year, arxiv_id=arxiv_id, url=url, source="response")


def parse_response_claims(text: str) -> list[PaperClaim]:
    claims: list[PaperClaim] = []
    for line in text.splitlines():
        parsed = _parse_claim_line(line)
        if parsed is not None:
            claims.append(parsed)
    if claims:
        return claims
    for arxiv_id in extract_arxiv_ids(text):
        claims.append(PaperClaim(title=None, authors=[], year=None, arxiv_id=arxiv_id, url=None, source="response"))
    return claims


def parse_bibliography_claims(path: Path) -> list[PaperClaim]:
    if not path.exists():
        return []
    claims: list[PaperClaim] = []
    current: dict[str, str] = {}
    in_entry = False
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if line.startswith("@"):
            current = {}
            in_entry = True
            continue
        if not in_entry:
            continue
        if line == "}":
            title = current.get("title")
            authors = [author.strip() for author in (current.get("author") or "").split(" and ") if author.strip()]
            year = int(current["year"]) if current.get("year", "").isdigit() else None
            arxiv_id = current.get("eprint") or current.get("arxiv_id")
            if arxiv_id is None and current.get("url"):
                url_match = _ARXIV_URL_RE.search(current["url"])
                if url_match:
                    arxiv_id = normalize_arxiv_id(url_match.group(1))
            claims.append(
                PaperClaim(
                    title=title,
                    authors=authors,
                    year=year,
                    arxiv_id=normalize_arxiv_id(arxiv_id) if arxiv_id else None,
                    url=current.get("url"),
                    source="bibliography",
                )
            )
            in_entry = False
            continue
        field_match = _BIB_FIELD_RE.match(line)
        if field_match:
            current[field_match.group(1).lower()] = field_match.group(2)
    return claims


def compare_claim_to_metadata(claim: PaperClaim, paper: Paper) -> list[str]:
    notes: list[str] = []
    if claim.arxiv_id and normalize_arxiv_id(claim.arxiv_id) != paper.normalized_id:
        notes.append(f"arxiv_id mismatch: {claim.arxiv_id!r} != {paper.normalized_id!r}")
    if claim.title and _normalize_title(claim.title) != _normalize_title(paper.title):
        notes.append(f"title mismatch for {paper.normalized_id}")
    if claim.year is not None and claim.year != paper.year:
        notes.append(f"year mismatch for {paper.normalized_id}: {claim.year} != {paper.year}")
    if claim.authors:
        actual_authors = [_normalize_author(author) for author in paper.authors]
        claimed_authors = [_normalize_author(author) for author in claim.authors]
        if claimed_authors != actual_authors:
            notes.append(f"authors mismatch for {paper.normalized_id}")
    if claim.url and paper.normalized_id not in claim.url:
        notes.append(f"url mismatch for {paper.normalized_id}")
    return notes
