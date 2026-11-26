"""Tests de l'API HTTP (FastAPI TestClient) — protège les contrats exposés.

Couvre notamment l'export d'un run « document » (`docx_doc` / `md_doc`) qui
était rejeté en 400 avant d'atteindre la branche document.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402
import pymupdf  # noqa: E402

from app import pdf  # noqa: E402
import json  # noqa: E402

from app.main import _doc_path, app, save_run  # noqa: E402

client = TestClient(app)


def _pdf_bytes() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 90), "Spindle Density and Overnight Consolidation", fontsize=17, fontname="helv")
    y = 120
    for line in [
        "Abstract",
        "Sleep spindles are oscillatory bursts of non-rapid eye movement sleep and predict memory.",
        "We recorded 64 participants and found that spindle density predicts recall accuracy.",
        "1. Methods",
        "Overnight polysomnography was scored by two raters with a validated detector.",
        "2. Results",
        "Spindle density correlated with retention (r = 0.41) and explained 31% more variance.",
        "3. Conclusion",
        "A limitation is the correlational design; future work should use stimulation.",
    ]:
        page.insert_text((72, y), line, fontsize=10, fontname="helv")
        y += 16
    data = doc.tobytes()
    doc.close()
    return data


def _document_run() -> str:
    doc = pdf.analyse(_pdf_bytes(), "spindles.pdf")
    doc["id"] = "abcd1234ef56"  # 12 caractères hexadécimaux, format exigé
    doc.setdefault("uploaded_at", "2026-01-01T00:00:00+00:00")
    doc["size_bytes"] = len(_pdf_bytes())
    _doc_path(doc["id"]).write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    analysis = pdf.build_document_review(doc, None)
    run = {
        "id": "c0ffee123456",
        "kind": "document",
        "query": "spindles.pdf",
        "mode": "pdf",
        "mode_label": "Lecture de PDF",
        "created_at": "2026-01-01T00:00:00+00:00",
        "parent_id": None,
        "elapsed_ms": 1,
        "steps": [],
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
        "review": {"stats": {"n_sources": 0, "n_themes": 0, "year_min": None, "year_max": None,
                             "total_citations": 0, "databases": {}, "n_retrieved": 0,
                             "n_with_abstract": 0}},
        "artifacts": ["docx_doc", "md_doc"],
    }
    save_run(run)
    return run["id"]


def test_health():
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert "pdf" in body["modes"]


def test_document_export_docx_doc():
    run_id = _document_run()
    r = client.get(f"/api/runs/{run_id}/export/docx_doc")
    assert r.status_code == 200, r.text
    assert r.content[:2] == b"PK"  # OOXML
    assert "attachment" in r.headers["content-disposition"]


def test_document_export_md_doc():
    run_id = _document_run()
    r = client.get(f"/api/runs/{run_id}/export/md_doc")
    assert r.status_code == 200, r.text
    text = r.content.decode("utf-8")
    assert "p." in text and "Spindle" in text


def test_unknown_format_rejected():
    run_id = _document_run()
    assert client.get(f"/api/runs/{run_id}/export/exe").status_code == 400


def test_document_ask_stateless():
    doc = pdf.analyse(_pdf_bytes(), "spindles.pdf")
    r = client.post("/api/documents/ask", json={"document": doc, "question": "spindle density", "k": 3})
    assert r.status_code == 200
    hits = r.json()["hits"]
    assert hits and all("page" in h for h in hits)


def test_document_analyse_stateless():
    doc = pdf.analyse(_pdf_bytes(), "spindles.pdf")
    r = client.post("/api/documents/analyse", json={"document": doc})
    assert r.status_code == 200
    assert r.json()["stats"]["pages"] >= 1


def test_render_poster_png_stateless():
    from app import poster
    from tests.test_modes import _review
    layout = poster.build_poster(_review(), "sleep spindles")
    r = client.post("/api/render/poster.png", json={"poster": layout})
    assert r.status_code == 200, r.text
    assert r.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert r.headers["content-type"] == "image/png"


def test_render_chart_svg_stateless():
    from tests.test_modes import _review
    r = client.post("/api/render/chart.svg", json={"review": _review(), "which": "years"})
    assert r.status_code == 200, r.text
    assert r.text.startswith("<svg")
    assert client.post("/api/render/chart.svg", json={"review": _review(), "which": "nope"}).status_code == 404


def test_asset_versioning_and_page_marker():
    """/api/version non caché + empreinte présente dans le HTML servi."""
    v = client.get("/api/version")
    assert v.status_code == 200
    assert "no-store" in v.headers["cache-control"]
    version = v.json()["version"]
    assert len(version) == 10
    for page in ("/", "/app"):
        r = client.get(page)
        assert r.status_code == 200
        assert f'<meta name="scholia-version" content="{version}">' in r.text
        assert "?v=DEV" not in r.text
        assert f"?v={version}" in r.text
        assert r.headers["cache-control"] == "no-cache, must-revalidate"
