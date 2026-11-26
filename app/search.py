"""Fédération de recherche bibliographique.

Interroge plusieurs bases savantes ouvertes (OpenAlex, arXiv, PubMed), normalise
les notices dans un schéma commun, déduplique et classe le corpus candidat.

Aucune clé d'API n'est nécessaire : ces trois sources sont ouvertes. Le paramètre
`mailto` identifie poliment l'application auprès d'OpenAlex.
"""
from __future__ import annotations

import re
import time
import unicodedata
import xml.etree.ElementTree as ET
from typing import Any, Iterable

import httpx

MAILTO = "scholia.app@example.org"
USER_AGENT = f"Scholia/0.1 (research workspace; mailto:{MAILTO})"
TIMEOUT = httpx.Timeout(20.0, connect=8.0)

ATOM = {"a": "http://www.w3.org/2005/Atom"}
_ARXIV_STOP = {"the", "and", "for", "with", "from", "how", "what", "why", "into", "using", "based", "about"}
ARXIV_NS = {"arxiv": "http://arxiv.org/schemas/atom"}


# --------------------------------------------------------------------------- #
# utilitaires
# --------------------------------------------------------------------------- #
def norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", (text or "").lower())
    text = "".join(c for c in text if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def _abstract_from_inverted(inv: dict[str, list[int]] | None) -> str:
    """OpenAlex fournit les abstracts sous forme d'index inversé."""
    if not inv:
        return ""
    positions: list[tuple[int, str]] = []
    for word, idxs in inv.items():
        for i in idxs:
            positions.append((i, word))
    positions.sort(key=lambda x: x[0])
    return " ".join(w for _, w in positions)


def _clean_abstract(raw: str) -> str:
    text = re.sub(r"<[^>]+>", " ", raw or "")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _norm_doi(doi: str | None) -> str | None:
    if not doi:
        return None
    doi = doi.strip()
    doi = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", doi, flags=re.I)
    return doi.lower() or None


def _record(
    *,
    db: str,
    ext_id: str,
    title: str,
    year: int | None,
    authors: list[str],
    venue: str,
    doi: str | None,
    url: str,
    abstract: str,
    citations: int,
    relevance: float,
    pdf: str | None = None,
    kind: str = "article",
) -> dict[str, Any]:
    return {
        "source_db": db,
        "ext_id": ext_id,
        "title": re.sub(r"\s+", " ", title or "").strip(),
        "year": year,
        "authors": [a for a in authors if a][:8],
        "venue": venue or "",
        "doi": _norm_doi(doi),
        "url": url,
        "abstract": _clean_abstract(abstract),
        "citations": int(citations or 0),
        "relevance": float(relevance or 0.0),
        "pdf": pdf,
        "kind": kind,
    }


# --------------------------------------------------------------------------- #
# OpenAlex
# --------------------------------------------------------------------------- #
def search_openalex(query: str, limit: int = 40) -> list[dict[str, Any]]:
    params = {
        "search": query,
        "per-page": min(limit, 100),
        "sort": "relevance_score:desc",
        "mailto": MAILTO,
        "select": (
            "id,doi,title,display_name,publication_year,authorships,primary_location,"
            "cited_by_count,abstract_inverted_index,type,open_access,relevance_score"
        ),
    }
    with httpx.Client(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT}) as client:
        r = client.get("https://api.openalex.org/works", params=params)
        r.raise_for_status()
        payload = r.json()

    out: list[dict[str, Any]] = []
    for w in payload.get("results", []):
        title = w.get("title") or w.get("display_name") or ""
        if not title:
            continue
        authors = [
            (a.get("author") or {}).get("display_name", "")
            for a in (w.get("authorships") or [])
        ]
        loc = w.get("primary_location") or {}
        src = loc.get("source") or {}
        oa = w.get("open_access") or {}
        out.append(
            _record(
                db="OpenAlex",
                ext_id=w.get("id", ""),
                title=title,
                year=w.get("publication_year"),
                authors=authors,
                venue=src.get("display_name") or "",
                doi=w.get("doi"),
                url=(w.get("doi") or w.get("id") or ""),
                abstract=_abstract_from_inverted(w.get("abstract_inverted_index")),
                citations=w.get("cited_by_count") or 0,
                relevance=w.get("relevance_score") or 0.0,
                pdf=oa.get("oa_url"),
                kind=w.get("type") or "article",
            )
        )
    return out


# --------------------------------------------------------------------------- #
# arXiv
# --------------------------------------------------------------------------- #
def search_arxiv(query: str, limit: int = 20) -> list[dict[str, Any]]:
    # arXiv n'aime pas les longues phrases entre guillemets : on combine des termes
    terms = [t for t in re.findall(r"[A-Za-z][A-Za-z\-]{2,}", query) if t.lower() not in _ARXIV_STOP][:8]
    if not terms:
        return []
    search_query = " AND ".join(f"all:{t}" for t in terms)
    params = {
        "search_query": search_query,
        "start": 0,
        "max_results": min(limit, 50),
        "sortBy": "relevance",
        "sortOrder": "descending",
    }
    with httpx.Client(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT}) as client:
        r = client.get("https://export.arxiv.org/api/query", params=params)
        r.raise_for_status()
        root = ET.fromstring(r.text)

    out: list[dict[str, Any]] = []
    for i, entry in enumerate(root.findall("a:entry", ATOM)):
        title = (entry.findtext("a:title", default="", namespaces=ATOM) or "").strip()
        if not title:
            continue
        summary = entry.findtext("a:summary", default="", namespaces=ATOM) or ""
        published = entry.findtext("a:published", default="", namespaces=ATOM) or ""
        authors = [
            (a.findtext("a:name", default="", namespaces=ATOM) or "")
            for a in entry.findall("a:author", ATOM)
        ]
        link = entry.findtext("a:id", default="", namespaces=ATOM) or ""
        doi = entry.findtext("arxiv:doi", default=None, namespaces=ARXIV_NS)
        journal = entry.findtext("arxiv:journal_ref", default="", namespaces=ARXIV_NS) or "arXiv preprint"
        out.append(
            _record(
                db="arXiv",
                ext_id=link,
                title=title,
                year=int(published[:4]) if published[:4].isdigit() else None,
                authors=authors,
                venue=journal,
                doi=doi,
                url=link.replace("http://", "https://"),
                abstract=summary,
                citations=0,
                relevance=float(max(0.0, 1.0 - i * 0.04)),
                pdf=link.replace("http://", "https://").replace("/abs/", "/pdf/"),
                kind="preprint",
            )
        )
    return out


# --------------------------------------------------------------------------- #
# PubMed (E-utilities, sans clé)
# --------------------------------------------------------------------------- #
def search_pubmed(query: str, limit: int = 15) -> list[dict[str, Any]]:
    base = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"
    with httpx.Client(timeout=TIMEOUT, headers={"User-Agent": USER_AGENT}) as client:
        r = client.get(
            f"{base}/esearch.fcgi",
            params={"db": "pubmed", "term": query, "retmax": min(limit, 30), "retmode": "json", "sort": "relevance"},
        )
        r.raise_for_status()
        ids = (r.json().get("esearchresult", {}) or {}).get("idlist", []) or []
        if not ids:
            return []
        r2 = client.get(
            f"{base}/efetch.fcgi",
            params={"db": "pubmed", "id": ",".join(ids), "retmode": "xml"},
        )
        r2.raise_for_status()
        root = ET.fromstring(r2.text)

    out: list[dict[str, Any]] = []
    for i, art in enumerate(root.findall(".//PubmedArticle")):
        title = "".join(art.find(".//ArticleTitle").itertext()) if art.find(".//ArticleTitle") is not None else ""
        if not title:
            continue
        abs_parts = [
            "".join(node.itertext())
            for node in art.findall(".//Abstract/AbstractText")
        ]
        journal = art.findtext(".//Journal/Title", default="") or ""
        year = art.findtext(".//JournalIssue/PubDate/Year") or art.findtext(".//JournalIssue/PubDate/MedlineDate", default="") or ""
        authors = []
        for a in art.findall(".//AuthorList/Author"):
            last = a.findtext("LastName") or ""
            initials = a.findtext("Initials") or ""
            if last:
                authors.append(f"{last} {initials}".strip())
        doi = None
        for eid in art.findall(".//ELocationID"):
            if (eid.get("EIdType") or "").lower() == "doi":
                doi = (eid.text or "").strip()
        pmid = art.findtext(".//PMID", default="")
        out.append(
            _record(
                db="PubMed",
                ext_id=pmid,
                title=title,
                year=int(year[:4]) if year[:4].isdigit() else None,
                authors=authors,
                venue=journal,
                doi=doi,
                url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/" if pmid else "",
                abstract=" ".join(abs_parts),
                citations=0,
                relevance=float(max(0.0, 1.0 - i * 0.05)),
                kind="article",
            )
        )
    return out


# --------------------------------------------------------------------------- #
# fusion / classement
# --------------------------------------------------------------------------- #
def dedupe(records: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    seen_doi: dict[str, dict[str, Any]] = {}
    seen_title: dict[str, dict[str, Any]] = {}
    out: list[dict[str, Any]] = []
    for rec in records:
        t = norm(rec["title"])[:120]
        d = rec.get("doi")
        if d and d in seen_doi:
            _merge(seen_doi[d], rec)
            continue
        if t and t in seen_title:
            _merge(seen_title[t], rec)
            continue
        out.append(rec)
        if d:
            seen_doi[d] = rec
        if t:
            seen_title[t] = rec
    return out


def _merge(keep: dict[str, Any], other: dict[str, Any]) -> None:
    """Fusionne deux notices identiques en conservant la meilleure info."""
    if len(other.get("abstract") or "") > len(keep.get("abstract") or ""):
        keep["abstract"] = other["abstract"]
    if not keep.get("doi") and other.get("doi"):
        keep["doi"] = other["doi"]
    keep["citations"] = max(keep.get("citations", 0), other.get("citations", 0))
    keep["relevance"] = max(keep.get("relevance", 0), other.get("relevance", 0))
    dbs = set((keep.get("source_db") or "").split(" + "))
    if other.get("source_db"):
        dbs.add(other["source_db"])
    keep["source_db"] = " + ".join(sorted(x for x in dbs if x))
    if not keep.get("pdf") and other.get("pdf"):
        keep["pdf"] = other["pdf"]


def rank(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    import math

    if not records:
        return []
    max_rel = max((r["relevance"] for r in records), default=1) or 1
    max_cit = max((r["citations"] for r in records), default=0) or 1
    this_year = time.gmtime().tm_year
    for r in records:
        rel = r["relevance"] / max_rel
        cit = math.log1p(r["citations"]) / math.log1p(max_cit)
        recency = 0.0
        if r.get("year"):
            recency = max(0.0, 1.0 - min(20, this_year - r["year"]) / 20.0)
        has_abs = 0.10 if len(r.get("abstract") or "") > 250 else 0.0
        r["score"] = round(0.45 * rel + 0.28 * cit + 0.17 * recency + has_abs, 4)
    records.sort(key=lambda r: r["score"], reverse=True)
    return records


def federated_search(
    query: str,
    limit: int = 40,
    sources: tuple[str, ...] = ("openalex", "arxiv", "pubmed"),
) -> dict[str, Any]:
    """Lance les requêtes en parallèle et renvoie un corpus normalisé."""
    from concurrent.futures import ThreadPoolExecutor

    jobs: dict[str, Any] = {}
    if "openalex" in sources:
        jobs["OpenAlex"] = lambda: search_openalex(query, limit)
    if "arxiv" in sources:
        jobs["arXiv"] = lambda: search_arxiv(query, max(10, limit // 2))
    if "pubmed" in sources:
        jobs["PubMed"] = lambda: search_pubmed(query, max(8, limit // 3))

    collected: list[dict[str, Any]] = []
    per_source: dict[str, int] = {}
    errors: dict[str, str] = {}

    with ThreadPoolExecutor(max_workers=3) as pool:
        futures = {name: pool.submit(fn) for name, fn in jobs.items()}
        for name, fut in futures.items():
            try:
                recs = fut.result(timeout=25)
                per_source[name] = len(recs)
                collected.extend(recs)
            except Exception as exc:  # pragma: no cover - réseau
                per_source[name] = 0
                errors[name] = f"{type(exc).__name__}: {exc}"

    merged = rank(dedupe(collected))
    return {"records": merged, "per_source": per_source, "errors": errors}
