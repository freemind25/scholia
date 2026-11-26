"""Lecture de PDF : extraction par page, structure, chunking, citations paginées.

Aucun contenu n'est inventé : toutes les sorties sont soit des statistiques sur le
document (pages, mots, figures, références), soit des extraits verbatim accompagnés
de leur numéro de page.
"""
from __future__ import annotations

import math
import re
import statistics
from collections import Counter
from typing import Any

import pymupdf

from .review import CUE, STOP, _contains, _jaccard, _sentences, _tokens

HEADING_RE = re.compile(
    r"^(?:\d+(?:\.\d+)*\.?\s+)?(abstract|résumé|resume|introduction|background|related work|"
    r"état de l'art|state of the art|method(?:s|ology)?|matériel et méthodes|materials and methods|"
    r"approach|results?|résultats|experiments?|discussion|conclusion(?:s)?|limitations?|"
    r"future work|acknowledg(?:e)?ments?|references|bibliography|bibliographie|références|appendix)\b",
    re.I,
)

REF_HEADING_RE = re.compile(r"^(references|bibliography|bibliographie|références|literature cited)\s*$", re.I)


# --------------------------------------------------------------------------- #
# extraction
# --------------------------------------------------------------------------- #
def extract_pages(data: bytes) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    try:
        doc = pymupdf.open(stream=data, filetype="pdf")
    except Exception as exc:  # pragma: no cover
        raise ValueError(f"PDF illisible : {exc}") from exc

    pages: list[dict[str, Any]] = []
    all_sizes: list[float] = []
    for index, page in enumerate(doc):
        payload = page.get_text("dict")
        blocks: list[dict[str, Any]] = []
        for block in payload.get("blocks", []):
            if block.get("type") != 0:
                continue
            spans: list[str] = []
            size = 0.0
            bold = False
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    spans.append(span.get("text", ""))
                    size = max(size, float(span.get("size", 0) or 0))
                    bold = bold or bool(int(span.get("flags", 0)) & 16)
                spans.append(" ")
            text = re.sub(r"\s+", " ", " ".join(spans)).strip()
            if len(text) < 2:
                continue
            bbox = block.get("bbox") or (0, 0, 0, 0)
            blocks.append({
                "text": text,
                "size": round(size, 1),
                "bold": bold,
                "y": round(float(bbox[1]), 1),
                "x": round(float(bbox[0]), 1),
            })
            all_sizes.append(size)
        pages.append({
            "n": index + 1,
            "height": round(float(page.rect.height), 1),
            "blocks": blocks,
            "images": len(page.get_images(full=True)),
            "chars": sum(len(b["text"]) for b in blocks),
        })

    body = statistics.median(all_sizes) if all_sizes else 10.0
    meta = {
        "pages": len(pages),
        "body_size": round(body, 1),
        "images": sum(p["images"] for p in pages),
        "chars": sum(p["chars"] for p in pages),
    }
    meta["words"] = sum(len(" ".join(b["text"] for b in pg["blocks"]).split()) for pg in pages)
    return pages, meta


NOISE = re.compile(
    r"(arxiv:|doi\.org|https?://|©|copyright|preprint|under review|proceedings of|"
    r"volume \d|vol\. \d|issn|isbn|downloaded from)",
    re.I,
)


def _title_guess(pages: list[dict[str, Any]], filename: str) -> str:
    """Titre = plus gros texte de la moitié haute de la première page, hors mentions éditoriales."""
    if not pages:
        return filename
    page = pages[0]
    height = page.get("height") or 800
    candidates = [
        b for b in page["blocks"]
        if 18 <= len(b["text"]) <= 260
        and b.get("y", 0) < height * 0.5
        and not NOISE.search(b["text"])
        and not re.fullmatch(r"[\d\s.,;:–—-]+", b["text"])
        and len(b["text"].split()) >= 3
    ]
    if not candidates:
        return filename
    candidates.sort(key=lambda b: (-b["size"], b.get("y", 0)))
    head = candidates[0]
    # le titre est souvent réparti sur 2–3 blocs de même taille, empilés
    merged = [head]
    for block in sorted(candidates, key=lambda b: b.get("y", 0)):
        if block is head or block["text"] in {m["text"] for m in merged}:
            continue
        if abs(block["size"] - head["size"]) <= 1.2 and 0 < block.get("y", 0) - merged[-1].get("y", 0) < 120:
            merged.append(block)
        if len(merged) >= 3:
            break
    title = " ".join(m["text"] for m in merged)
    _title_guess.last_y = max(m.get("y", 0) for m in merged)
    return title[:240].strip() or filename


def _authors_guess(pages: list[dict[str, Any]], title: str, last_y: float = 0.0) -> str:
    """Ligne d'auteurs = premier bloc sous le titre, hors affiliations et résumé."""
    if not pages:
        return ""
    for block in sorted(pages[0]["blocks"], key=lambda b: b.get("y", 0)):
        text = block["text"]
        if block.get("y", 0) <= last_y + 4:
            continue
        if len(text) < 5 or len(text) > 220:
            continue
        if NOISE.search(text) or re.search(r"(abstract|résumé|keywords|mots-clés)", text, re.I):
            continue
        if re.search(r"\d{3,}|@", text):
            continue
        if re.search(r"[A-ZÀ-Ý][a-zà-ÿ]+", text):
            return text
    return ""


def _structure(pages: list[dict[str, Any]], body_size: float, title: str = "") -> list[dict[str, Any]]:
    """Segmente le document en sections d'après les titres détectés (taille de police)."""
    sections: list[dict[str, Any]] = []
    current = {"heading": "En-tête", "page_start": 1, "page_end": 1, "paragraphs": []}
    for page in pages:
        for block in page["blocks"]:
            text = block["text"]
            clean = text.strip()
            if NOISE.search(clean) or len(clean) < 4:
                is_heading = False
            elif re.search(r"[.,;:]$", clean) and not HEADING_RE.match(clean):
                is_heading = False
            else:
                is_heading = (
                    len(clean) <= 120
                    and block["size"] >= body_size * 1.12
                    and len(clean.split()) <= 14
                ) or (len(clean) <= 90 and HEADING_RE.match(clean) and clean.count(" ") <= 10)
            if is_heading:
                if title and clean[:110].lower() == title[:110].lower().strip():
                    clean = "En-tête"
                if current["paragraphs"] or current["heading"] != "En-tête":
                    current["page_end"] = page["n"]
                    sections.append(current)
                current = {
                    "heading": clean,
                    "page_start": page["n"],
                    "page_end": page["n"],
                    "paragraphs": [],
                }
            else:
                current["paragraphs"].append({"text": text, "page": page["n"]})
                current["page_end"] = page["n"]
    if current["paragraphs"]:
        sections.append(current)
    return [s for s in sections if s["paragraphs"] or s["heading"] != "En-tête"]


def _content_blocks(pages: list[dict[str, Any]]) -> list[tuple[int, dict[str, Any]]]:
    """Blocs de corps de texte, en s'arrêtant au début de la bibliographie."""
    out: list[tuple[int, dict[str, Any]]] = []
    for page in pages:
        for block in page["blocks"]:
            if REF_HEADING_RE.match(block["text"].strip()):
                return out
            out.append((page["n"], block))
    return out


def _chunks(pages: list[dict[str, Any]], target: int = 900, overlap: int = 160) -> list[dict[str, Any]]:
    """Découpe le corps du texte en passages d'environ `target` caractères."""
    chunks: list[dict[str, Any]] = []
    buf, buf_page = "", 1
    for page_no, block in _content_blocks(pages):
        text = block["text"]
        if len(buf) + len(text) + 1 <= target:
            if not buf:
                buf_page = page_no
            buf = (buf + " " + text).strip()
            continue
        if buf:
            chunks.append({"id": len(chunks), "page": buf_page, "text": buf})
            buf = (buf[-overlap:] + " " + text).strip()
        else:
            buf = text
        buf_page = page_no
    if len(buf) > 80:
        chunks.append({"id": len(chunks), "page": buf_page, "text": buf})
    return chunks


def _references(pages: list[dict[str, Any]]) -> dict[str, Any]:
    collecting = False
    parts: list[str] = []
    for page in pages:
        for block in page["blocks"]:
            if REF_HEADING_RE.match(block["text"].strip()):
                collecting = True
                continue
            if collecting:
                if re.match(r"^(appendix|annexe|supplementary)\b", block["text"], re.I):
                    collecting = False
                    continue
                parts.append(block["text"])

    raw = " ".join(parts)
    if not raw:
        return {"count": 0, "raw": "", "years": []}
    # découpage heuristique : entrées commençant par [n], un chiffre, ou une initiale suivie d'un nom
    entries = re.split(r"(?=(?:\[\d{1,3}\]|\b\d{1,3}\.\s)(?=[A-ZÀ-Ý]))", raw)
    entries = [e.strip(" ;") for e in entries if len(e.strip()) > 40]
    current = 2026
    years = [int(y) for y in re.findall(r"\b(?:19|20)\d{2}\b", raw) if 1950 <= int(y) <= current]
    return {
        "count": len(entries) if entries else raw.count("doi") + 1,
        "raw": raw[:6000],
        "years": [min(years), max(years)] if years else [],
        "entries": entries[:80],
    }


# --------------------------------------------------------------------------- #
# analyse et rédaction
# --------------------------------------------------------------------------- #
def _table_like(sentence: str) -> bool:
    tokens = sentence.split()
    if len(tokens) < 4:
        return True
    numeric = sum(1 for t in tokens if re.search(r"\d", t))
    if numeric / len(tokens) > 0.32:
        return True
    if sentence.count(",") > max(4, len(tokens) * 0.3):
        return True
    return False


def _pick_sentences(paragraphs: list[dict[str, Any]], *, cue: str | None, k: int, used: set[str]) -> list[dict[str, Any]]:
    scored: list[tuple[float, str, int]] = []
    for para in paragraphs:
        for idx, sent in enumerate(_sentences(para["text"])):
            key = sent[:90].lower()
            if key in used or _table_like(sent):
                continue
            score = 0.0
            if cue and CUE[cue].search(sent):
                score += 3.0
            if re.search(r"\d", sent):
                score += 0.5
            if 120 <= len(sent) <= 320:
                score += 0.6
            score += max(0.0, 1.2 - 0.4 * idx)
            scored.append((score, sent, para["page"]))
    scored.sort(key=lambda x: x[0], reverse=True)
    out: list[dict[str, Any]] = []
    for score, sent, page in scored:
        if any(_jaccard(sent, o["text"]) > 0.45 for o in out):
            continue
        used.add(sent[:90].lower())
        out.append({"text": sent, "pages": [page], "cites": []})
        if len(out) >= k:
            break
    return out


def _df_idf(chunks: list[dict[str, Any]]) -> tuple[dict[str, float], dict[int, dict[str, float]]]:
    n = len(chunks) or 1
    df: Counter[str] = Counter()
    toks = []
    for chunk in chunks:
        t = [w for w in _tokens(chunk["text"]) if w not in STOP and len(w) > 3]
        toks.append(t)
        df.update(set(t))
    idf = {w: math.log(1 + n / c) for w, c in df.items()}
    vectors: dict[int, dict[str, float]] = {}
    for chunk, t in zip(chunks, toks):
        tf = Counter(t)
        vec = {w: (1 + math.log(c)) * idf.get(w, 1.0) for w, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
        vectors[chunk["id"]] = {w: v / norm for w, v in vec.items()}
    return idf, vectors


def retrieve(doc: dict[str, Any], question: str, k: int = 5) -> list[dict[str, Any]]:
    chunks = doc.get("chunks", [])
    if not chunks or not question.strip():
        return []
    idf, vectors = _df_idf(chunks)
    q_tokens = [w for w in _tokens(question) if w not in STOP and len(w) > 3]
    if not q_tokens:
        return []
    q_tf = Counter(q_tokens)
    q_vec = {w: (1 + math.log(c)) * idf.get(w, 1.0) for w, c in q_tf.items()}
    norm = math.sqrt(sum(v * v for v in q_vec.values())) or 1.0
    q_vec = {w: v / norm for w, v in q_vec.items()}

    ranked = []
    for chunk in chunks:
        sim = sum(v * vectors[chunk["id"]].get(w, 0.0) for w, v in q_vec.items())
        if sim > 0:
            ranked.append((sim, chunk))
    ranked.sort(key=lambda x: x[0], reverse=True)

    out = []
    for sim, chunk in ranked[:k]:
        sentences = _sentences(chunk["text"]) or [chunk["text"][:300]]
        best = max(sentences, key=lambda s: sum(1 for w in q_tokens if _contains(s.lower(), w)))
        out.append({
            "text": best,
            "page": chunk["page"],
            "score": round(sim, 3),
            "context": chunk["text"][:700],
        })
    return out


def build_document_review(doc: dict[str, Any], question: str | None = None) -> dict[str, Any]:
    pages = doc["pages"]
    sections = _structure(pages, doc["meta"]["body_size"], doc["meta"].get("title") or "")
    used: set[str] = set()

    def find(*patterns: str) -> list[dict[str, Any]]:
        rx = re.compile("|".join(patterns), re.I)
        found = [s for s in sections if rx.search(s["heading"])]
        return found or []

    def paragraphs_of(secs: list[dict[str, Any]]) -> list[dict[str, Any]]:
        out = []
        for s in secs:
            out.extend(s["paragraphs"])
        return out or [p for s in sections for p in s["paragraphs"]]

    abstract_secs = find(r"abstract", r"résumé", r"summary")
    method_secs = find(
        r"method", r"méthode", r"approach", r"materials", r"experimental",
        r"architect", r"training", r"model", r"protocol", r"dataset", r"données",
    )
    result_secs = find(r"result", r"résultat", r"experiment", r"évaluation", r"evaluation")
    limit_secs = find(r"limitation", r"discussion", r"future", r"conclusion")
    refs_secs = [s for s in sections if REF_HEADING_RE.match(s["heading"].strip())]

    refs = doc.get("references") or {}
    meta = doc["meta"]
    sections_out: list[dict[str, Any]] = []

    lead_facts = (
        f"{meta['pages']} page(s) · {meta['words']:,} mots · {meta['images']} image(s) · "
        f"{len(sections)} section(s) détectée(s)"
        + (f" · {refs.get('count', 0)} référence(s)" if refs.get("count") else "")
    ).replace(",", " ")

    exec_evidence = []
    if abstract_secs:
        exec_evidence = _pick_sentences(paragraphs_of(abstract_secs), cue=None, k=4, used=used)
    if not exec_evidence:
        first_pages = [p for s in sections[:3] for p in s["paragraphs"]]
        exec_evidence = _pick_sentences(first_pages, cue="framing", k=3, used=used)

    sections_out.append({
        "id": "resume",
        "kind": "intro",
        "heading": "Résumé et cadre",
        "lead": lead_facts + " — extraits verbatim du texte intégral, page indiquée.",
        "evidence": exec_evidence,
    })

    generic = {
        (doc.get("meta", {}).get("title") or "").strip().lower(),
        (doc.get("filename") or "").strip().lower(),
    }
    if question and question.strip().lower() not in generic:
        hits = retrieve(doc, question, k=4)
        sections_out.append({
            "id": "question",
            "kind": "theme",
            "heading": f"Passages pertinents — « {question} »",
            "lead": "Récupération lexicale (TF-IDF) sur les chunks du PDF ; aucune reformulation.",
            "evidence": [{"text": h["text"], "pages": [h["page"]], "cites": []} for h in hits],
        })

    if method_secs:
        sections_out.append({
            "id": "methode",
            "kind": "methods",
            "heading": "Méthode",
            "lead": f"Section(s) : {', '.join(s['heading'][:60] for s in method_secs[:3])}.",
            "evidence": _pick_sentences(paragraphs_of(method_secs), cue="methods", k=4, used=used),
        })
    if result_secs:
        sections_out.append({
            "id": "resultats",
            "kind": "results",
            "heading": "Résultats",
            "lead": "Énoncés de résultats, chiffres inclus.",
            "evidence": _pick_sentences(paragraphs_of(result_secs), cue="results", k=4, used=used),
        })
    if limit_secs:
        sections_out.append({
            "id": "limites",
            "kind": "gaps",
            "heading": "Limites déclarées",
            "lead": "Formulations de limites et perspectives telles qu'écrites par les auteurs.",
            "evidence": _pick_sentences(paragraphs_of(limit_secs), cue="gaps", k=4, used=used),
        })

    # structure détaillée
    struct = []
    seen_headings: set[str] = set()
    for s in sections[:60]:
        words = sum(len(p["text"].split()) for p in s["paragraphs"])
        key = s["heading"].lower()[:80]
        if words < 5 or len(s["heading"]) < 4 or key in seen_headings:
            continue
        seen_headings.add(key)
        struct.append({
            "heading": s["heading"][:160],
            "page_start": s["page_start"],
            "page_end": s["page_end"],
            "words": words,
        })

    return {
        "kind": "document_review",
        "title": meta.get("title") or doc.get("filename", "Document"),
        "question": question,
        "stats": {
            "pages": meta["pages"],
            "words": meta["words"],
            "images": meta["images"],
            "sections": len(sections),
            "references": refs.get("count", 0),
            "ref_years": refs.get("years", []),
            "chunks": len(doc.get("chunks", [])),
        },
        "sections": sections_out,
        "structure": struct,
        "notes": [
            "Extraction PyMuPDF page par page ; les citations indiquent la page d'origine.",
            "La structure est déduite de la taille de police et des intitulés de section : à vérifier.",
            "Aucun contenu n'est ajouté au document source : tout est extrait verbatim.",
        ],
    }


def analyse(data: bytes, filename: str) -> dict[str, Any]:
    pages, meta = extract_pages(data)
    if not pages:
        raise ValueError("PDF sans texte extractible (scan ? OCR non disponible).")
    meta["title"] = _title_guess(pages, filename)
    meta["authors"] = _authors_guess(pages, meta["title"], getattr(_title_guess, "last_y", 0.0))
    return {
        "filename": filename,
        "pages": pages,
        "meta": meta,
        "chunks": _chunks(pages),
        "references": _references(pages),
    }
