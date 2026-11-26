"""Tests de la chaîne PDF : extraction, structure, récupération, exports.

Le PDF de test est généré à la volée (PyMuPDF) : aucun réseau, aucun fichier externe.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pymupdf  # noqa: E402

from app import exports, pdf  # noqa: E402

TITLE = "Sleep Spindles and Memory Consolidation in Humans"
AUTHORS = "Alice Martin, Bertrand Lopez, Chen Wei"
BODY = [
    ("Abstract", "Sleep spindles are bursts of oscillatory activity that accompany non-rapid eye movement sleep. "
                 "We tested whether spindle density predicts overnight memory consolidation in 64 young adults. "
                 "Results show that spindle density predicts recall with 27% higher accuracy than slow-wave power alone. "
                 "However, the design is correlational and future work should manipulate spindles directly."),
    ("1. Introduction", "Memory consolidation during sleep has been studied for decades. "
                        "The hippocampus replays waking patterns during slow-wave sleep, while spindles are thought to "
                        "coordinate cortical reactivation. It remains unclear which parameter of spindles matters most."),
    ("2. Methods", "We recorded overnight polysomnography in 64 participants using a 64-channel montage. "
                   "Spindles were detected automatically with a validated algorithm and verified by two scorers. "
                   "Memory was tested with a 120-word paired-associate task before and after sleep."),
    ("3. Results", "Spindle density was associated with retention (r = 0.41, p < 0.01). "
                   "Participants in the upper quartile of spindle density retained 31% more pairs than the lower quartile. "
                   "Slow-wave activity alone explained 12% of the variance."),
    ("4. Discussion", "These findings suggest that spindles index a favourable window for consolidation. "
                      "A limitation of this study is the correlational design; causal claims require stimulation. "
                      "Future research should combine targeted memory reactivation with spindle-timed stimulation."),
]


def make_pdf() -> bytes:
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 90), TITLE, fontsize=19, fontname="helv")
    page.insert_text((72, 115), AUTHORS, fontsize=10, fontname="helv")
    y = 150
    for heading, paragraph in BODY:
        page.insert_text((72, y), heading, fontsize=13, fontname="helv")
        y += 18
        words = paragraph.split()
        line = ""
        for w in words:
            if len(line) + len(w) > 85:
                page.insert_text((72, y), line, fontsize=10, fontname="helv")
                y += 13
                line = w
            else:
                line = (line + " " + w).strip()
        if line:
            page.insert_text((72, y), line, fontsize=10, fontname="helv")
            y += 13
        y += 10
    page.insert_text((72, y + 10), "References", fontsize=13, fontname="helv")
    page.insert_text((72, y + 26), "[1] Smith J. (2019). Sleep and memory. Nature Neuroscience.", fontsize=9, fontname="helv")
    page.insert_text((72, y + 40), "[2] Doe A. (2021). Spindle detection. Journal of Sleep Research.", fontsize=9, fontname="helv")
    data = doc.tobytes()
    doc.close()
    return data


def test_extraction_and_metadata():
    doc = pdf.analyse(make_pdf(), "spindles.pdf")
    assert doc["meta"]["pages"] == 1
    assert doc["meta"]["words"] > 100
    assert "Spindles" in doc["meta"]["title"]
    assert doc["chunks"], "au moins un passage indexé"
    assert doc["references"]["count"] >= 1


def test_structure_and_sections():
    doc = pdf.analyse(make_pdf(), "spindles.pdf")
    review = pdf.build_document_review(doc, None)
    headings = [s["heading"] for s in review["sections"]]
    assert headings[0] == "Résumé et cadre"
    assert any("Méthode" in h for h in headings)
    assert any("Résultats" in h for h in headings)
    assert any("Limites" in h for h in headings)
    pages = [p for s in review["sections"] for ev in s["evidence"] for p in ev["pages"]]
    assert pages and all(p >= 1 for p in pages)


def test_retrieval_cites_pages():
    doc = pdf.analyse(make_pdf(), "spindles.pdf")
    hits = pdf.retrieve(doc, "which spindle parameter predicts retention?", k=3)
    assert hits, "au moins un passage pertinent"
    assert all(isinstance(h["page"], int) and h["page"] >= 1 for h in hits)
    joined = " ".join(h["text"].lower() for h in hits)
    assert "spindle" in joined


def test_document_exports():
    doc = pdf.analyse(make_pdf(), "spindles.pdf")
    review = pdf.build_document_review(doc, "spindle density and memory")
    meta = {"filename": "spindles.pdf", "title": doc["meta"]["title"], "authors": doc["meta"]["authors"]}
    docx = exports.document_review_to_docx(review, meta)
    md = exports.document_review_to_markdown(review, meta)
    assert docx[:2] == b"PK" and len(docx) > 5000
    assert md.startswith("# ") and "p. 1" in md


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
