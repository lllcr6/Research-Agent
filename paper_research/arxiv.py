from __future__ import annotations

import datetime as dt
import re
import xml.etree.ElementTree as ET
from typing import Iterable, Literal

import requests

from .models import Paper, normalize_arxiv_id

ARXIV_API_URL = "https://export.arxiv.org/api/query"
ARXIV_ABS_URL = "https://arxiv.org/abs/{arxiv_id}"
ARXIV_PDF_URL = "https://arxiv.org/pdf/{arxiv_id}.pdf"
ATOM_NS = "{http://www.w3.org/2005/Atom}"
ArxivSortMode = Literal["relevance", "recent"]


def map_sort_mode(sort_by: ArxivSortMode) -> str:
    if sort_by == "recent":
        return "lastUpdatedDate"
    return "relevance"

def collapse_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def build_arxiv_search_query(query: str) -> str:
    query = collapse_whitespace(query)
    if not query:
        return "all:*"
    if re.search(r"\b[a-zA-Z.]+:", query):
        return query
    stopwords = {"a", "an", "and", "for", "in", "of", "on", "the", "to", "with"}
    terms: list[str] = []
    for token in re.findall(r'"[^"]+"|\S+', query):
        token = token.strip('"')
        if not token or token.lower() in stopwords:
            continue
        if " " in token:
            terms.append(f'all:"{token}"')
        else:
            terms.append(f"all:{token}")
    return "+AND+".join(terms) if terms else f'all:"{query}"'


def parse_arxiv_feed(xml_text: str) -> list[Paper]:
    root = ET.fromstring(xml_text)
    papers: list[Paper] = []
    for entry in root.findall(f"{ATOM_NS}entry"):
        abs_url = ""
        pdf_url = None
        for link in entry.findall(f"{ATOM_NS}link"):
            rel = link.attrib.get("rel", "")
            title = link.attrib.get("title", "")
            href = link.attrib.get("href", "")
            mime = link.attrib.get("type", "")
            if rel == "alternate":
                abs_url = href
            if title == "pdf" or mime == "application/pdf":
                pdf_url = href

        raw_id = (entry.findtext(f"{ATOM_NS}id") or "").strip()
        arxiv_id = normalize_arxiv_id(raw_id)
        title = collapse_whitespace(entry.findtext(f"{ATOM_NS}title") or "")
        authors = [
            collapse_whitespace(author.findtext(f"{ATOM_NS}name", default=""))
            for author in entry.findall(f"{ATOM_NS}author")
        ]
        published = entry.findtext(f"{ATOM_NS}published")
        updated = entry.findtext(f"{ATOM_NS}updated")
        summary = entry.findtext(f"{ATOM_NS}summary")
        categories = [cat.attrib.get("term", "") for cat in entry.findall(f"{ATOM_NS}category")]
        categories = [cat for cat in categories if cat]
        if not abs_url:
            abs_url = ARXIV_ABS_URL.format(arxiv_id=arxiv_id)
        if pdf_url is None:
            pdf_url = ARXIV_PDF_URL.format(arxiv_id=arxiv_id)
        papers.append(
            Paper(
                arxiv_id=arxiv_id,
                title=collapse_whitespace(title),
                authors=[author for author in authors if author],
                published=published,
                updated=updated,
                summary=collapse_whitespace(summary) if summary else None,
                categories=categories,
                abs_url=abs_url,
                pdf_url=pdf_url,
            )
        )
    return papers


def score_paper(paper: Paper, keywords: list[str], recent_years: int | None) -> tuple[int, int, str]:
    haystack = " ".join(
        [
            paper.title.lower(),
            " ".join(paper.authors).lower(),
            (paper.summary or "").lower(),
            " ".join(paper.categories).lower(),
        ]
    )
    keyword_score = sum(1 for keyword in keywords if keyword.lower() in haystack)
    year = paper.year or 0
    recency_score = year if recent_years is not None else 0
    return keyword_score, recency_score, paper.title.lower()


def filter_papers(
    papers: list[Paper],
    *,
    keywords: list[str] | None = None,
    categories: list[str] | None = None,
    year_min: int | None = None,
    year_max: int | None = None,
    recent_years: int | None = None,
    limit: int | None = None,
) -> list[Paper]:
    keywords = [keyword.strip() for keyword in (keywords or []) if keyword.strip()]
    categories = [category.strip() for category in (categories or []) if category.strip()]
    current_year = dt.date.today().year
    filtered: list[Paper] = []
    for paper in papers:
        year = paper.year
        if year_min is not None and (year is None or year < year_min):
            continue
        if year_max is not None and (year is None or year > year_max):
            continue
        if recent_years is not None:
            threshold = current_year - max(recent_years - 1, 0)
            if year is None or year < threshold:
                continue
        if categories and not any(
            cat.lower() in {paper_cat.lower() for paper_cat in paper.categories}
            for cat in categories
        ):
            continue
        if keywords:
            haystack = " ".join(
                [paper.title.lower(), (paper.summary or "").lower(), " ".join(paper.categories).lower()]
            )
            if not any(keyword.lower() in haystack for keyword in keywords):
                continue
        filtered.append(paper)

    filtered.sort(key=lambda paper: score_paper(paper, keywords, recent_years), reverse=True)
    if limit is not None:
        return filtered[:limit]
    return filtered


def arxiv_query(
    query: str,
    *,
    max_results: int = 20,
    keywords: list[str] | None = None,
    categories: list[str] | None = None,
    year_min: int | None = None,
    year_max: int | None = None,
    recent_years: int | None = None,
    sort_by: ArxivSortMode = "relevance",
) -> list[Paper]:
    params = {
        "search_query": build_arxiv_search_query(query),
        "start": 0,
        "max_results": max(1, min(max_results * 3, 100)),
        "sortBy": map_sort_mode(sort_by),
        "sortOrder": "descending",
    }
    response = requests.get(
        ARXIV_API_URL,
        params=params,
        timeout=30,
        headers={"User-Agent": "paper-research-agent/1.0"},
    )
    response.raise_for_status()
    papers = parse_arxiv_feed(response.text)
    return filter_papers(
        papers,
        keywords=keywords,
        categories=categories,
        year_min=year_min,
        year_max=year_max,
        recent_years=recent_years,
        limit=max_results,
    )


def format_paper_summary(paper: Paper) -> str:
    year = paper.year or "unknown"
    authors = ", ".join(paper.authors[:3]) if paper.authors else "unknown authors"
    if len(paper.authors) > 3:
        authors += ", et al."
    categories = ", ".join(paper.categories) if paper.categories else "none"
    return f"- {paper.arxiv_id} | {paper.title} | {authors} | {year} | categories: {categories}"
