from __future__ import annotations

import datetime as dt
import re
import time
import xml.etree.ElementTree as ET
from typing import Iterable, Literal

try:
    import requests
except ModuleNotFoundError:  # pragma: no cover - fallback for local test envs
    class _RequestsFallback:
        def get(self, *args, **kwargs):  # noqa: ANN001, ARG002
            raise ModuleNotFoundError("The requests package is required for arXiv queries.")

    requests = _RequestsFallback()  # type: ignore[assignment]

from .models import Paper, normalize_arxiv_id

ARXIV_API_URL = "https://export.arxiv.org/api/query"
ARXIV_ABS_URL = "https://arxiv.org/abs/{arxiv_id}"
ARXIV_PDF_URL = "https://arxiv.org/pdf/{arxiv_id}.pdf"
ATOM_NS = "{http://www.w3.org/2005/Atom}"
ArxivSortMode = Literal["relevance", "recent"]
ARXIV_CATEGORIES = {
    "cs.AI",
    "cs.AR",
    "cs.CC",
    "cs.CE",
    "cs.CG",
    "cs.CL",
    "cs.CR",
    "cs.CV",
    "cs.CY",
    "cs.DB",
    "cs.DC",
    "cs.DL",
    "cs.DM",
    "cs.DS",
    "cs.ET",
    "cs.FL",
    "cs.GL",
    "cs.GR",
    "cs.GT",
    "cs.HC",
    "cs.IR",
    "cs.IT",
    "cs.LG",
    "cs.LO",
    "cs.MA",
    "cs.MM",
    "cs.MS",
    "cs.NA",
    "cs.NE",
    "cs.NI",
    "cs.OH",
    "cs.OS",
    "cs.PF",
    "cs.PL",
    "cs.RO",
    "cs.SC",
    "cs.SD",
    "cs.SE",
    "cs.SI",
    "cs.SY",
    "econ.EM",
    "econ.GN",
    "econ.TH",
    "eess.AS",
    "eess.IV",
    "eess.SP",
    "eess.SY",
    "math.AC",
    "math.AG",
    "math.AP",
    "math.AT",
    "math.CA",
    "math.CO",
    "math.CT",
    "math.CV",
    "math.DG",
    "math.DS",
    "math.FA",
    "math.GM",
    "math.GN",
    "math.GR",
    "math.GT",
    "math.HO",
    "math.IT",
    "math.KT",
    "math.LO",
    "math.MG",
    "math.MP",
    "math.NA",
    "math.NT",
    "math.OA",
    "math.OC",
    "math.PR",
    "math.QA",
    "math.RA",
    "math.RT",
    "math.SG",
    "math.SP",
    "math.ST",
    "astro-ph.CO",
    "astro-ph.EP",
    "astro-ph.GA",
    "astro-ph.HE",
    "astro-ph.IM",
    "astro-ph.SR",
    "cond-mat.dis-nn",
    "cond-mat.mes-hall",
    "cond-mat.mtrl-sci",
    "cond-mat.other",
    "cond-mat.quant-gas",
    "cond-mat.soft",
    "cond-mat.stat-mech",
    "cond-mat.str-el",
    "cond-mat.supr-con",
    "gr-qc",
    "hep-ex",
    "hep-lat",
    "hep-ph",
    "hep-th",
    "math-ph",
    "nlin.AO",
    "nlin.CD",
    "nlin.CG",
    "nlin.PS",
    "nlin.SI",
    "nucl-ex",
    "nucl-th",
    "physics.acc-ph",
    "physics.ao-ph",
    "physics.app-ph",
    "physics.atm-clus",
    "physics.atom-ph",
    "physics.bio-ph",
    "physics.chem-ph",
    "physics.class-ph",
    "physics.comp-ph",
    "physics.data-an",
    "physics.ed-ph",
    "physics.flu-dyn",
    "physics.gen-ph",
    "physics.geo-ph",
    "physics.hist-ph",
    "physics.ins-det",
    "physics.med-ph",
    "physics.optics",
    "physics.plasm-ph",
    "physics.pop-ph",
    "physics.soc-ph",
    "physics.space-ph",
    "quant-ph",
    "q-bio.BM",
    "q-bio.CB",
    "q-bio.GN",
    "q-bio.MN",
    "q-bio.NC",
    "q-bio.OT",
    "q-bio.PE",
    "q-bio.QM",
    "q-bio.SC",
    "q-bio.TO",
    "q-fin.CP",
    "q-fin.EC",
    "q-fin.GN",
    "q-fin.MF",
    "q-fin.PM",
    "q-fin.PR",
    "q-fin.RM",
    "q-fin.ST",
    "q-fin.TR",
    "stat.AP",
    "stat.CO",
    "stat.ME",
    "stat.ML",
    "stat.OT",
    "stat.TH",
}


def map_sort_mode(sort_by: ArxivSortMode) -> str:
    if sort_by == "recent":
        return "lastUpdatedDate"
    return "relevance"

def collapse_whitespace(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip()


def normalize_string_list(value: list[str] | str | None) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    return [item for item in value if isinstance(item, str)]


def normalize_categories(value: list[str] | str | None) -> list[str]:
    categories = [category.strip() for category in normalize_string_list(value) if category.strip()]
    return [category for category in categories if category in ARXIV_CATEGORIES]


def build_submitted_date_range(
    year_min: int | None = None,
    year_max: int | None = None,
    recent_years: int | None = None,
) -> str | None:
    current_year = dt.date.today().year
    if recent_years is not None:
        recent_years = max(1, min(int(recent_years), 20))
        year_min = current_year - recent_years + 1
        year_max = current_year
    if year_min is None and year_max is None:
        return None
    year_min = year_min or 1900
    year_max = year_max or current_year
    if year_min > year_max:
        year_min, year_max = year_max, year_min
    return f"submittedDate:[{year_min:04d}01010000 TO {year_max:04d}12312359]"


def build_category_query(categories: list[str] | str | None) -> str | None:
    categories = normalize_categories(categories)
    if not categories:
        return None
    if len(categories) == 1:
        return f"cat:{categories[0]}"
    return "(" + " OR ".join(f"cat:{category}" for category in categories) + ")"


def combine_query_parts(*parts: str | None) -> str:
    parts = [part for part in parts if part]
    return " AND ".join(parts) if parts else "all:*"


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
    return " AND ".join(terms) if terms else f'all:"{query}"'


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


def fetch_arxiv_feed(params: dict[str, object], *, max_attempts: int = 3) -> str:
    for attempt in range(max_attempts):
        response = requests.get(
            ARXIV_API_URL,
            params=params,
            timeout=120,
            headers={"User-Agent": "paper-research-agent/1.0"},
        )
        if response.status_code != 429:
            response.raise_for_status()
            return response.text

        if attempt + 1 >= max_attempts:
            response.raise_for_status()

        retry_after = response.headers.get("Retry-After")
        if retry_after is not None:
            try:
                delay = max(0.0, float(retry_after))
            except ValueError:
                delay = 2.0 * (attempt + 1)
        else:
            delay = 2.0 * (attempt + 1)
        time.sleep(delay)

    return ""


def arxiv_query(
    query: str,
    *,
    max_results: int = 20,
    categories: list[str] | str | None = None,
    year_min: int | None = None,
    year_max: int | None = None,
    recent_years: int | None = None,
    sort_by: ArxivSortMode = "relevance",
) -> list[Paper]:
    search_query = combine_query_parts(
        build_arxiv_search_query(query),
        build_category_query(categories),
        build_submitted_date_range(
            year_min=year_min,
            year_max=year_max,
            recent_years=recent_years,
        ),
    )
    params = {
        "search_query": search_query,
        "start": 0,
        "max_results": max(1, min(max_results, 50)),
        "sortBy": map_sort_mode(sort_by),
        "sortOrder": "descending",
    }
    xml_text = fetch_arxiv_feed(params)
    if not xml_text:
        return []
    return parse_arxiv_feed(xml_text)[:max_results]


def format_paper_summary(paper: Paper) -> str:
    year = paper.year or "unknown"
    authors = ", ".join(paper.authors[:3]) if paper.authors else "unknown authors"
    if len(paper.authors) > 3:
        authors += ", et al."
    categories = ", ".join(paper.categories) if paper.categories else "none"
    return f"- {paper.arxiv_id} | {paper.title} | {authors} | {year} | categories: {categories}"
