"""Scholia — espace de travail de recherche (prototype full-stack).

Lancement :  uvicorn app.main:app --reload --port 8000
"""
from __future__ import annotations

import hashlib
import json
import re
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import (datalab, design as designmod, exports, figure, gap as gapmod, manuscript,
               pdf as pdfmod, peer, polish as polishmod, poster as postermod, report as reportmod,
               search, tools)
from .proposal import build_proposal, proposal_to_docx
from .review import build_review
from . import synth
from .store import BASE_DIR, DOCS_DIR, EPHEMERAL, RUNS_DIR

STATIC = BASE_DIR / "static"
DATA = RUNS_DIR
MAX_UPLOAD = 30 * 1024 * 1024

MODES: dict[str, dict[str, Any]] = {
    "lite": {
        "label": "Lite",
        "description": "Recherche rapide, 10 sources, synthèse courte",
        "limit": 12,
        "artifacts": ["docx", "bib", "md"],
    },
    "review": {
        "label": "Revue de littérature",
        "description": "40 sources lues, synthèse thématique sourcée",
        "limit": 40,
        "artifacts": ["docx", "pptx", "bib", "ris", "md", "csv", "figure"],
    },
    "slides": {
        "label": "Diapositives",
        "description": "Deck PowerPoint éditable avec notes d'orateur",
        "limit": 28,
        "artifacts": ["pptx", "docx", "bib", "figure"],
    },
    "figure": {
        "label": "Figure scientifique",
        "description": "Carte thématique et chronologie exportables en SVG",
        "limit": 30,
        "artifacts": ["figure", "csv", "bib"],
    },
    "grant": {
        "label": "Projet de financement",
        "description": "Trame de projet : état de l'art, objectifs, risques",
        "limit": 32,
        "artifacts": ["proposal", "docx", "bib"],
    },
    "poster": {
        "label": "Poster académique",
        "description": "Poster trois colonnes (SVG vectoriel + PNG) ancré sur le corpus",
        "limit": 30,
        "artifacts": ["poster", "docx", "bib"],
    },
    "peer": {
        "label": "Évaluation par les pairs",
        "description": "Grille de lecture en neuf points sur un manuscrit importé ou collé",
        "limit": 0,
        "artifacts": ["docx", "md"],
    },
    "manuscript": {
        "label": "Composition de manuscrit",
        "description": "Assemblage IMRaD sourcé, bibliographie cohérente",
        "limit": 36,
        "artifacts": ["docx", "md", "bib"],
    },
    "data": {
        "label": "Analyse de données",
        "description": "Statistiques descriptives du corpus et graphiques SVG",
        "limit": 36,
        "artifacts": ["csv", "docx"],
    },
    "gap": {
        "label": "Lacune de recherche",
        "description": "Verdict sur la lacune : lacunes déclarées, saturation, fraîcheur",
        "limit": 36,
        "artifacts": ["docx", "md", "bib"],
    },
    "design": {
        "label": "Design & plan d'analyse",
        "description": "Design recommandé, échantillon, plan d'analyse, calendrier",
        "limit": 36,
        "artifacts": ["docx", "md", "bib"],
    },
    "polish": {
        "label": "Polissage de manuscrit",
        "description": "Passe de lisibilité déterministe sur un texte ou un PDF",
        "limit": 0,
        "artifacts": ["docx", "md"],
    },
    "pdf": {
        "label": "Lecture de PDF",
        "description": "Texte intégral d'un PDF : structure, extraits cités par page, questions",
        "limit": 0,
        "artifacts": ["docx_doc", "md_doc"],
    },
}

app = FastAPI(title="Scholia", version="0.1.0", docs_url="/api/docs")
app.mount("/static", StaticFiles(directory=STATIC), name="static")


# --------------------------------------------------------------------------- #
# modèles
# --------------------------------------------------------------------------- #
class RunRequest(BaseModel):
    query: str = Field(min_length=3, max_length=600)
    mode: str = "review"
    sources: list[str] = Field(default_factory=lambda: ["openalex", "arxiv", "pubmed"])
    document_id: str | None = None
    text: str | None = None


class RefineRequest(BaseModel):
    instruction: str = Field(min_length=2, max_length=400)
    mode: str | None = None


# --------------------------------------------------------------------------- #
# persistance
# --------------------------------------------------------------------------- #
def _path(run_id: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{12}", run_id):
        raise HTTPException(404, "run introuvable")
    return DATA / f"{run_id}.json"


def save_run(run: dict[str, Any]) -> None:
    _path(run["id"]).write_text(json.dumps(run, ensure_ascii=False), encoding="utf-8")


def load_run(run_id: str) -> dict[str, Any]:
    path = _path(run_id)
    if not path.exists():
        raise HTTPException(404, "run introuvable")
    return json.loads(path.read_text(encoding="utf-8"))


def list_runs(limit: int = 30) -> list[dict[str, Any]]:
    items = []
    for path in sorted(DATA.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]:
        try:
            run = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        items.append({
            "id": run["id"],
            "kind": run.get("kind", "literature"),
            "query": run["query"],
            "mode": run["mode"],
            "mode_label": MODES.get(run["mode"], {}).get("label", run["mode"]),
            "created_at": run["created_at"],
            "n_sources": run.get("review", {}).get("stats", {}).get("n_sources", 0),
            "pages": (run.get("document") or {}).get("pages", 0),
        })
    return items


# --------------------------------------------------------------------------- #
# pages
# --------------------------------------------------------------------------- #
def _asset_version() -> str:
    """Empreinte des fichiers statiques : change dès qu'un JS/CSS change."""
    digest = hashlib.md5()
    for path in sorted((STATIC / "js").glob("*.js")) + sorted((STATIC / "css").glob("*.css")):
        # Empreinte du CONTENU (et non des dates) : un redéploiement à
        # l'identique ne déclenche donc pas de faux bandeau « nouvelle version ».
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:10]


def _page(name: str) -> HTMLResponse:
    """Sert une page en remplaçant le marqueur de version des assets.

    Sans cela, un onglet resté ouvert après un déploiement continue d'exécuter
    l'ancien JavaScript : les nouveaux modes n'apparaissent jamais.
    """
    version = _asset_version()
    html = (STATIC / name).read_text(encoding="utf-8").replace("?v=DEV", f"?v={version}")
    # L'empreinte voyage aussi dans la page : version-check.js la compare au
    # serveur et propose un rechargement dès qu'un déploiement est passé.
    tag = f'<meta name="scholia-version" content="{version}">'
    if "<meta charset" in html:
        html = html.replace("<head>", "<head>\n" + tag, 1)
    return HTMLResponse(html, headers={"Cache-Control": "no-cache, must-revalidate"})


@app.get("/api/version")
def asset_version() -> JSONResponse:
    """Empreinte courante des assets — interrogée par les onglets ouverts."""
    return JSONResponse({"version": _asset_version()},
                        headers={"Cache-Control": "no-store, max-age=0"})


@app.get("/", response_class=HTMLResponse)
def landing() -> HTMLResponse:
    return _page("index.html")


@app.get("/app", response_class=HTMLResponse)
def workspace() -> HTMLResponse:
    return _page("workspace.html")


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {
        "ok": True,
        "modes": list(MODES),
        "time": datetime.now(timezone.utc).isoformat(),
        "storage": {"ephemeral": EPHEMERAL, "runs": len(list(DATA.glob("*.json"))), "documents": len(list(DOCS_DIR.glob("*.json")))},
    }


# --------------------------------------------------------------------------- #
# recherche simple
# --------------------------------------------------------------------------- #
@app.get("/api/search")
def api_search(
    q: str = Query(min_length=2, max_length=400),
    limit: int = Query(20, ge=1, le=100),
    sources: str = "openalex,arxiv,pubmed",
) -> dict[str, Any]:
    started = time.perf_counter()
    selected = tuple(s.strip() for s in sources.split(",") if s.strip())
    payload = search.federated_search(q, limit=limit, sources=selected)
    return {
        "query": q,
        "elapsed_ms": int((time.perf_counter() - started) * 1000),
        "per_source": payload["per_source"],
        "errors": payload["errors"],
        "count": len(payload["records"]),
        "records": payload["records"][:limit],
    }


# --------------------------------------------------------------------------- #
# documents (PDF)
# --------------------------------------------------------------------------- #
def _doc_path(doc_id: str) -> Path:
    if not re.fullmatch(r"[a-f0-9]{12}", doc_id):
        raise HTTPException(404, "document introuvable")
    return DOCS_DIR / f"{doc_id}.json"


def load_doc(doc_id: str) -> dict[str, Any]:
    path = _doc_path(doc_id)
    if not path.exists():
        raise HTTPException(404, "document introuvable")
    return json.loads(path.read_text(encoding="utf-8"))


def list_docs(limit: int = 40) -> list[dict[str, Any]]:
    items = []
    for path in sorted(DOCS_DIR.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:limit]:
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        items.append({
            "id": doc["id"],
            "filename": doc["filename"],
            "title": doc["meta"].get("title") or doc["filename"],
            "pages": doc["meta"].get("pages", 0),
            "words": doc["meta"].get("words", 0),
            "uploaded_at": doc["uploaded_at"],
        })
    return items


@app.post("/api/documents")
async def upload_document(file: UploadFile = File(...)) -> dict[str, Any]:
    data = await file.read()
    if not data:
        raise HTTPException(400, "fichier vide")
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "fichier trop volumineux (30 Mo max)")
    if not data[:5].startswith(b"%PDF"):
        raise HTTPException(400, "ce fichier ne semble pas être un PDF")
    try:
        analysed = pdfmod.analyse(data, file.filename or "document.pdf")
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc

    doc_id = uuid.uuid4().hex[:12]
    doc = {
        "id": doc_id,
        "filename": file.filename or "document.pdf",
        "uploaded_at": datetime.now(timezone.utc).isoformat(),
        "size_bytes": len(data),
        **analysed,
    }
    _doc_path(doc_id).write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    return {
        "id": doc_id,
        "document": doc,
        "filename": doc["filename"],
        "title": doc["meta"].get("title"),
        "authors": doc["meta"].get("authors"),
        "pages": doc["meta"].get("pages"),
        "words": doc["meta"].get("words"),
        "images": doc["meta"].get("images"),
        "references": doc["references"].get("count"),
    }


class DocumentPayload(BaseModel):
    document: dict[str, Any]
    question: str | None = Field(default=None, max_length=400)


class AskDocPayload(BaseModel):
    document: dict[str, Any]
    question: str = Field(min_length=3, max_length=400)
    k: int = Field(default=5, ge=1, le=10)


@app.post("/api/documents/analyse")
def analyse_payload(payload: DocumentPayload) -> dict[str, Any]:
    """Analyse un document transmis dans la requête (aucun stockage serveur)."""
    doc = payload.document
    if not doc.get("pages"):
        raise HTTPException(400, "document vide")
    return pdfmod.build_document_review(doc, payload.question)


@app.post("/api/documents/ask")
def ask_payload(payload: AskDocPayload) -> dict[str, Any]:
    """Recherche de passages dans un document transmis (aucun stockage serveur)."""
    hits = pdfmod.retrieve(payload.document, payload.question, k=payload.k)
    return {
        "question": payload.question,
        "hits": hits,
        "note": "Récupération lexicale (TF-IDF) sur les passages du PDF : aucune reformulation, la page est indiquée.",
    }


@app.get("/api/documents")
def api_documents(limit: int = 40) -> dict[str, Any]:
    return {"documents": list_docs(limit)}


@app.get("/api/documents/{doc_id}")
def api_document(doc_id: str) -> dict[str, Any]:
    doc = load_doc(doc_id)
    doc.pop("chunks", None)
    doc.pop("references", None)
    return doc


class AskPayload(BaseModel):
    question: str = Field(min_length=3, max_length=400)
    k: int = Field(default=5, ge=1, le=10)


@app.post("/api/documents/{doc_id}/ask")
def api_document_ask(doc_id: str, payload: AskPayload) -> dict[str, Any]:
    doc = load_doc(doc_id)
    hits = pdfmod.retrieve(doc, payload.question, k=payload.k)
    return {
        "question": payload.question,
        "hits": hits,
        "note": "Récupération lexicale (TF-IDF) sur les passages du PDF : aucune reformulation, la page est indiquée.",
    }


@app.delete("/api/documents/{doc_id}")
def api_document_delete(doc_id: str) -> dict[str, Any]:
    path = _doc_path(doc_id)
    if path.exists():
        path.unlink()
    return {"deleted": doc_id}


# --------------------------------------------------------------------------- #
# exécution d'un agent "run"
# --------------------------------------------------------------------------- #
TEXT_MODES = {"peer", "polish"}
REPORT_MODES = {"poster", "manuscript", "data", "gap", "design"}


def _source_text(text: str | None, document_id: str | None) -> tuple[str, str]:
    """Texte à analyser pour les modes hors corpus : champ `text` ou PDF importé."""
    if text and text.strip():
        return text.strip(), "texte collé"
    if document_id:
        doc = load_doc(document_id)
        body = "\n\n".join(page.get("text", "") for page in doc.get("pages", []))
        title = (doc.get("meta") or {}).get("title") or doc.get("filename") or "document.pdf"
        return body, title
    return "", ""


def _poster_report(review: dict[str, Any], query: str) -> dict[str, Any]:
    """Le poster est une mise en page : on l'enveloppe dans un rapport pour l'UI et les exports."""
    layout = postermod.build_poster(review, query)
    st = review["stats"]
    sections = []
    for column in layout["columns"]:
        bullets: list[str] = []
        evidence: list[dict[str, Any]] = []
        for block in column["blocks"]:
            if block["type"] == "p":
                bullets.append(block["text"])
            elif block["type"] == "li":
                bullets.extend(block["items"])
            else:
                evidence.extend(block["items"])
        sections.append({"heading": column["heading"], "bullets": bullets, "evidence": evidence})
    return {
        "title": f"Poster académique — {query}",
        "lead": (f"Mise en page trois colonnes ({layout['subtitle']}). Export vectoriel SVG et raster PNG "
                 "2400 × 1697 px, prêt pour impression A2 paysage."),
        "sections": sections,
        "poster": layout,
        "extras": {"kind": "poster", "subtitle": layout["subtitle"], "byline": layout["byline"],
                   "size": layout["size"], "svg": postermod.to_svg(layout)},
        "references": (review.get("sources") or [])[:6],
    }


def _data_report(review: dict[str, Any], query: str) -> dict[str, Any]:
    """Les trois graphiques voyagent dans le run : aucune dépendance au stockage serveur."""
    rep = datalab.analyse(review, query)
    # la lecture des chiffres reprend la rédaction de la revue (résultats + clôture)
    for sec in rep.get("sections", []):
        if sec.get("heading") == "Lecture des chiffres" and not sec.get("paragraphs"):
            sec["paragraphs"] = synth.paras(review, "results", 1) + synth.paras(review, "synthesis", 1)
    charts = rep["extras"].get("charts") or []
    builders = {"years": datalab.year_chart, "databases": datalab.database_chart,
                "citations": datalab.citations_chart}
    for chart in charts:
        chart["svg"] = builders[chart["route"]](review)
    return rep


def _report_steps(steps: list[dict[str, Any]], items: list[tuple[str, str, str]]) -> None:
    for key, label, detail in items:
        steps.append({"key": key, "label": label, "detail": detail, "duration_ms": 1, "status": "done"})


def _execute_text_report(
    run_id: str,
    mode: str,
    query: str,
    text: str | None,
    document_id: str | None,
    parent_id: str | None,
) -> dict[str, Any]:
    config = MODES[mode]
    t0 = time.perf_counter()
    body, origin = _source_text(text, document_id)
    label = body.strip().split("\n")[0]
    label = label if len(label) <= 88 else label[:85].rsplit(" ", 1)[0] + "…"
    if not body.strip():
        raise HTTPException(400, "mode sans corpus : fournir `text` ou `document_id`")
    steps: list[dict[str, Any]] = []
    if mode == "peer":
        payload = peer.simulate(body, query if len(query) > 8 else None)
        detail = (f"{len(body.split())} mots analysés · "
                  f"{payload['extras']['counts'].get('ok', 0)} critères présents sur {len(payload['extras']['items'])}")
        label = "Grille de lecture (9 critères)"
    else:
        payload = polishmod.polish(body)
        detail = f"{payload['extras']['metrics']['modifications']} modifications tracées · {origin}"
        label = "Passe de lisibilité déterministe"
    steps.append({"key": "read", "label": label, "detail": detail,
                  "duration_ms": int((time.perf_counter() - t0) * 1000), "status": "done"})
    run = {
        "id": run_id,
        "kind": "report",
        "query": label or query,
        "mode": mode,
        "mode_label": config["label"],
        "created_at": datetime.now(timezone.utc).isoformat(),
        "parent_id": parent_id,
        "elapsed_ms": sum(x["duration_ms"] for x in steps),
        "steps": steps,
        "report": payload,
        "document": {"filename": origin} if document_id else None,
        "review": {"stats": {"n_sources": 0, "n_themes": 0, "year_min": None, "year_max": None,
                             "total_citations": 0, "databases": {}, "n_retrieved": 0, "n_with_abstract": 0}},
        "artifacts": list(config["artifacts"]),
    }
    save_run(run)
    return run


def _execute_run(
    run_id: str,
    query: str,
    mode: str,
    sources: tuple[str, ...],
    parent_id: str | None = None,
    document_id: str | None = None,
    text: str | None = None,
) -> dict[str, Any]:
    config = MODES.get(mode, MODES["review"])
    steps: list[dict[str, Any]] = []

    if mode in TEXT_MODES:
        return _execute_text_report(run_id, mode, query, text, document_id, parent_id)

    if mode == "pdf" or document_id:
        return _execute_document_run(run_id, query, document_id, parent_id)

    def step(key: str, label: str, detail: str, fn):
        t0 = time.perf_counter()
        result = fn()
        steps.append({
            "key": key,
            "label": label,
            "detail": detail,
            "duration_ms": int((time.perf_counter() - t0) * 1000),
            "status": "done",
        })
        return result

    corpus = step(
        "search",
        "Recherche fédérée",
        f"OpenAlex · arXiv · PubMed — « {query} »",
        lambda: search.federated_search(query, limit=config["limit"], sources=sources),
    )
    records = corpus["records"]

    review = step(
        "read",
        "Lecture et indexation des abstracts",
        f"{sum(1 for r in records if r.get('abstract'))} abstracts exploitables sur {len(records)} notices",
        lambda: build_review(query, records),
    )

    themes = step(
        "cluster",
        "Regroupement thématique",
        f"{review['stats']['n_themes']} axes identifiés par recouvrement lexical",
        lambda: review["themes"],
    )

    step(
        "synthesize",
        "Synthèse sourcée",
        f"{sum(len(s['evidence']) for s in review['sections'])} extraits verbatim annotés",
        lambda: [len(s["evidence"]) for s in review["sections"]],
    )

    proposal = None
    artifacts = list(config["artifacts"])
    if mode == "grant":
        proposal = step(
            "proposal",
            "Rédaction de la trame de projet",
            "Objectifs, méthode, risques ancrés sur les lacunes déclarées",
            lambda: build_proposal(query, review),
        )

    if "figure" in artifacts:
        step(
            "figure",
            "Génération de la figure",
            "Carte thématique SVG + chronologie des publications",
            lambda: len(review["sources"]),
        )

    report = None
    if mode in REPORT_MODES:
        builders = {
            "poster": ("Mise en page du poster", "Colonnes problème / méthode / résultats",
                       lambda: _poster_report(review, query)),
            "manuscript": ("Assemblage IMRaD", "Introduction, méthode, résultats, discussion, limites",
                           lambda: manuscript.compose(review, query)),
            "data": ("Calculs statistiques", "Années, bases, citations, revues",
                     lambda: _data_report(review, query)),
            "gap": ("Évaluation de la lacune", "Lacunes déclarées, saturation, fraîcheur du corpus",
                    lambda: gapmod.assess(review, query)),
            "design": ("Plan de recherche", "Design, échantillon, analyses, calendrier",
                       lambda: designmod.plan(review, query)),
        }
        label, detail, fn = builders[mode]
        report = step("report", label, detail, fn)

    run = {
        "id": run_id,
        "kind": "report" if report else "literature",
        "query": query,
        "mode": mode,
        "mode_label": config["label"],
        "created_at": datetime.now(timezone.utc).isoformat(),
        "parent_id": parent_id,
        "elapsed_ms": sum(s["duration_ms"] for s in steps),
        "steps": steps,
        "search": {"per_source": corpus["per_source"], "errors": corpus["errors"], "retrieved": len(records)},
        "review": review,
        "proposal": proposal,
        "report": report,
        "themes": themes,
        "artifacts": [a for a in artifacts if not (a == "proposal" and proposal is None)],
    }
    save_run(run)
    return run


def _execute_document_run(
    run_id: str,
    query: str,
    document_id: str | None,
    parent_id: str | None = None,
) -> dict[str, Any]:
    if not document_id:
        raise HTTPException(400, "mode lecture : document_id requis")
    doc = load_doc(document_id)
    steps: list[dict[str, Any]] = []
    generic_queries = {
        (doc["meta"].get("title") or "").strip().lower(),
        (doc.get("filename") or "").strip().lower(),
    }
    question = None if query.strip().lower() in generic_queries else query

    t0 = time.perf_counter()
    analysis = pdfmod.build_document_review(doc, question)
    steps.append({
        "key": "read_pdf",
        "label": "Extraction du texte intégral",
        "detail": f"{analysis['stats']['pages']} page(s) · {analysis['stats']['words']} mots · {analysis['stats']['chunks']} passages indexés",
        "duration_ms": int((time.perf_counter() - t0) * 1000),
        "status": "done",
    })
    steps.append({
        "key": "structure",
        "label": "Détection de la structure",
        "detail": f"{analysis['stats']['sections']} section(s) · {analysis['stats']['references']} référence(s) détectée(s)",
        "duration_ms": 1,
        "status": "done",
    })
    steps.append({
        "key": "extract",
        "label": "Sélection des extraits cités",
        "detail": f"{sum(len(s['evidence']) for s in analysis['sections'])} extraits avec numéro de page",
        "duration_ms": 1,
        "status": "done",
    })
    steps.append({
        "key": "retrieval",
        "label": "Récupération ciblée (TF-IDF)",
        "detail": "Passages les plus proches de la question, sans reformulation",
        "duration_ms": 1,
        "status": "done",
    })

    run = {
        "id": run_id,
        "kind": "document",
        "query": query,
        "mode": "pdf",
        "mode_label": MODES["pdf"]["label"],
        "created_at": datetime.now(timezone.utc).isoformat(),
        "parent_id": parent_id,
        "elapsed_ms": sum(s["duration_ms"] for s in steps),
        "steps": steps,
        "document": {
            "id": doc["id"],
            "filename": doc["filename"],
            "title": doc["meta"].get("title"),
            "authors": doc["meta"].get("authors"),
            "pages": doc["meta"].get("pages"),
            "words": doc["meta"].get("words"),
            "images": doc["meta"].get("images"),
        },
        "doc_review": analysis,
        "review": {"stats": {"n_sources": 0, "n_themes": 0, "year_min": None, "year_max": None, "total_citations": 0, "databases": {}, "n_retrieved": 0, "n_with_abstract": 0}},
        "artifacts": ["docx_doc", "md_doc"],
    }
    save_run(run)
    return run


@app.post("/api/runs")
def create_run(payload: RunRequest) -> dict[str, Any]:
    if payload.mode not in MODES:
        raise HTTPException(400, f"mode inconnu : {payload.mode}")
    run_id = uuid.uuid4().hex[:12]
    if payload.mode == "pdf" or payload.document_id:
        return _execute_document_run(run_id, payload.query.strip(), payload.document_id)
    sources = tuple(s for s in payload.sources if s in {"openalex", "arxiv", "pubmed"}) or ("openalex",)
    return _execute_run(run_id, payload.query.strip(), payload.mode, sources,
                        document_id=payload.document_id, text=payload.text)


@app.get("/api/runs")
def api_runs(limit: int = 30) -> dict[str, Any]:
    return {"runs": list_runs(limit), "modes": MODES}


@app.get("/api/runs/{run_id}")
def api_run(run_id: str) -> dict[str, Any]:
    return load_run(run_id)


@app.post("/api/runs/{run_id}/refine")
def refine(run_id: str, payload: RefineRequest) -> dict[str, Any]:
    parent = load_run(run_id)
    query = payload.instruction.strip()
    target_mode = payload.mode or parent["mode"]
    if target_mode in TEXT_MODES:
        return _execute_text_report(uuid.uuid4().hex[:12], target_mode,
                                    f"{target_mode} — {parent['query'][:80]}", query, None, run_id)
    if not re.search(r"\b(pour|sur|autour|concernant|with|about)\b", query, re.I):
        query = f"{parent['query']} — {query}"
    return _execute_run(uuid.uuid4().hex[:12], query, payload.mode or parent["mode"],
                        ("openalex", "arxiv", "pubmed"), parent_id=run_id)


class ThemeRename(BaseModel):
    label: str = Field(min_length=2, max_length=120)


@app.patch("/api/runs/{run_id}/themes/{index}")
def rename_theme(run_id: str, index: int, payload: ThemeRename) -> dict[str, Any]:
    """Permet au chercheur de renommer un axe proposé automatiquement."""
    run = load_run(run_id)
    themes = run["review"].get("themes", [])
    if index < 0 or index >= len(themes):
        raise HTTPException(404, "axe introuvable")
    old = themes[index]["label"]
    new = payload.label.strip()
    themes[index]["label"] = new
    for sec in run["review"]["sections"]:
        if sec.get("heading") == old and sec.get("kind") == "theme":
            sec["heading"] = new
            break
    save_run(run)
    return {"ok": True, "label": new}


@app.delete("/api/runs/{run_id}")
def delete_run(run_id: str) -> dict[str, Any]:
    path = _path(run_id)
    if path.exists():
        path.unlink()
    for extra in DATA.glob(f"{run_id}.*"):
        extra.unlink(missing_ok=True)
    return {"deleted": run_id}


# --------------------------------------------------------------------------- #
# exports
# --------------------------------------------------------------------------- #
MEDIA = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "bib": "application/x-bibtex; charset=utf-8",
    "ris": "application/x-research-info-systems; charset=utf-8",
    "md": "text/markdown; charset=utf-8",
    "csv": "text/csv; charset=utf-8",
    "svg": "image/svg+xml",
}


def _slug(text: str) -> str:
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    return (text[:48] or "scholia")


@app.get("/api/runs/{run_id}/artifacts/figure.svg")
def artifact_figure(run_id: str, kind: str = "map") -> Response:
    run = load_run(run_id)
    svg = figure.timeline(run["review"]) if kind == "timeline" else figure.thematic_map(run["review"])
    return Response(svg, media_type="image/svg+xml")


@app.get("/api/runs/{run_id}/artifacts/poster.svg")
def artifact_poster_svg(run_id: str) -> Response:
    run = load_run(run_id)
    poster = (run.get("report") or {}).get("poster")
    if not poster:
        raise HTTPException(404, "ce run n'a pas de poster")
    return Response(postermod.to_svg(poster), media_type="image/svg+xml")


@app.get("/api/runs/{run_id}/artifacts/poster.png")
def artifact_poster_png(run_id: str) -> Response:
    run = load_run(run_id)
    poster = (run.get("report") or {}).get("poster")
    if not poster:
        raise HTTPException(404, "ce run n'a pas de poster")
    return Response(postermod.to_png(poster), media_type="image/png")


@app.get("/api/runs/{run_id}/artifacts/chart/{which}.svg")
def artifact_chart(run_id: str, which: str) -> Response:
    run = load_run(run_id)
    builders = {"years": datalab.year_chart, "databases": datalab.database_chart,
                "citations": datalab.citations_chart}
    if which not in builders:
        raise HTTPException(404, "graphique inconnu")
    return Response(builders[which](run["review"]), media_type="image/svg+xml")


class PosterRender(BaseModel):
    poster: dict[str, Any]


class ChartRender(BaseModel):
    review: dict[str, Any]
    which: str = "years"


@app.post("/api/render/poster.png")
def render_poster_png(payload: PosterRender) -> Response:
    """Rend le PNG à partir du poster transmis : fonctionne sans stockage serveur."""
    return Response(postermod.to_png(payload.poster), media_type="image/png")


@app.post("/api/render/chart.svg")
def render_chart_svg(payload: ChartRender) -> Response:
    builders = {"years": datalab.year_chart, "databases": datalab.database_chart,
                "citations": datalab.citations_chart}
    if payload.which not in builders:
        raise HTTPException(404, "graphique inconnu")
    return Response(builders[payload.which](payload.review), media_type="image/svg+xml")


@app.get("/api/runs/{run_id}/export/{fmt}")
def export_run(run_id: str, fmt: str) -> Response:
    run = load_run(run_id)
    fmt = fmt.lower()
    if fmt not in MEDIA and fmt not in {"proposal", "docx_doc", "md_doc", "poster", "png"}:
        raise HTTPException(400, "format non supporté")

    if run.get("kind") == "report":
        rep = run.get("report") or {}
        meta = {"mode_label": run.get("mode_label")}
        stem = _slug(run.get("query") or "scholia")
        if fmt in {"md", "md_doc"}:
            blob = reportmod.report_to_markdown(rep, meta).encode("utf-8")
            ext, media = "md", MEDIA["md"]
        elif fmt in {"docx", "docx_doc"}:
            blob = reportmod.report_to_docx(rep, meta)
            ext, media = "docx", MEDIA["docx"]
        elif fmt == "bib":
            blob = exports.sources_to_bibtex((rep.get("references") or run["review"]["sources"])).encode("utf-8")
            ext, media = "bib", MEDIA["bib"]
        elif fmt == "csv":
            blob = datalab.sources_csv(run["review"])
            ext, media = "csv", MEDIA["csv"]
        elif fmt == "poster":
            blob = postermod.to_svg(rep["poster"]).encode("utf-8")
            ext, media = "svg", MEDIA["svg"]
        elif fmt == "png":
            blob = postermod.to_png(rep["poster"])
            ext, media = "png", "image/png"
        else:
            raise HTTPException(400, f"format indisponible pour ce mode : {fmt}")
        filename = f"scholia-{run['mode']}-{stem}.{ext}"
        return Response(blob, media_type=media,
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})
    if run.get("kind") == "document" and fmt in {"docx", "docx_doc", "md", "md_doc"}:
        doc = load_doc(run["document"]["id"])
        if fmt.startswith("md"):
            payload = exports.document_review_to_markdown(run["doc_review"], run["document"]).encode("utf-8")
            ext = "md"
            media = MEDIA["md"]
        else:
            payload = exports.document_review_to_docx(run["doc_review"], run["document"])
            ext = "docx"
            media = MEDIA["docx"]
        filename = f"scholia-lecture-{_slug(run['document']['filename'])}.{ext}"
        return Response(payload, media_type=media,
                        headers={"Content-Disposition": f'attachment; filename="{filename}"'})
    if run["mode"] == "grant" and run.get("proposal") and fmt == "proposal":
        payload = proposal_to_docx(run["proposal"])
        ext = "docx"
    elif fmt == "docx":
        payload = exports.review_to_docx(run["review"])
        ext = "docx"
    elif fmt == "pptx":
        payload = exports.review_to_pptx(run["review"])
        ext = "pptx"
    elif fmt == "bib":
        payload = exports.sources_to_bibtex(run["review"]["sources"]).encode("utf-8")
        ext = "bib"
    elif fmt == "ris":
        payload = exports.sources_to_ris(run["review"]["sources"]).encode("utf-8")
        ext = "ris"
    elif fmt == "md":
        payload = exports.review_to_markdown(run["review"]).encode("utf-8")
        ext = "md"
    elif fmt == "csv":
        payload = exports.sources_to_csv(run["review"]["sources"])
        ext = "csv"
    else:
        raise HTTPException(400, "format non supporté pour ce run")
    filename = f"scholia-{_slug(run['query'])}.{ext}"
    return Response(
        payload,
        media_type=MEDIA[fmt] if fmt != "proposal" else MEDIA["docx"],
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# --------------------------------------------------------------------------- #
# outils autonomes
# --------------------------------------------------------------------------- #
class TextPayload(BaseModel):
    text: str = Field(min_length=1, max_length=40000)
    mode: str = "summary"


@app.post("/api/tools/summarize")
def tool_summarize(payload: TextPayload) -> dict[str, Any]:
    return tools.summarize(payload.text, payload.mode)


@app.post("/api/tools/humanize")
def tool_humanize(payload: TextPayload) -> dict[str, Any]:
    return tools.humanize(payload.text)


@app.post("/api/tools/detect")
def tool_detect(payload: TextPayload) -> dict[str, Any]:
    return tools.detect(payload.text)


@app.post("/api/tools/outline")
def tool_outline(payload: TextPayload) -> dict[str, Any]:
    return tools.outline(payload.text)


@app.get("/api/tools/citation")
def tool_citation(q: str = Query(min_length=2, max_length=300), style: str = "apa") -> dict[str, Any]:
    payload = search.federated_search(q, limit=5, sources=("openalex",))
    records = payload["records"][:5]
    return {"query": q, "style": style, "title": f"Résultats pour « {q} »", "records": records}


@app.get("/api/stats")
def api_stats() -> dict[str, Any]:
    runs = list_runs(200)
    return {
        "runs": len(runs),
        "sources_read": sum(r["n_sources"] for r in runs),
        "modes": MODES,
    }


@app.exception_handler(HTTPException)
def http_error(request, exc: HTTPException) -> JSONResponse:  # pragma: no cover
    return JSONResponse({"error": exc.detail}, status_code=exc.status_code)
