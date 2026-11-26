"""Tests hors ligne : moteur de synthèse, exports et outils (aucun appel réseau).

Lancer :  python -m pytest tests/ -q       (ou python tests/test_smoke.py)
"""
from __future__ import annotations

import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import exports, figure, tools  # noqa: E402
from app.proposal import build_proposal, proposal_to_docx  # noqa: E402
from app.review import build_review  # noqa: E402

ABSTRACTS = [
    (
        "Sleep-dependent memory consolidation in the human hippocampus",
        "Sleep plays a crucial role in memory stabilization and integration. "
        "We propose a two-stage model in which slow oscillations coordinate hippocampal replay. "
        "Across two experiments, participants showed a 23% improvement in delayed recall after sleep. "
        "However, the molecular mechanisms remain unclear and future work is needed to isolate them.",
        2021, 412,
    ),
    (
        "Sleep spindles and emotional memory trade-offs",
        "Emotional memories are preferentially consolidated during rapid eye movement sleep. "
        "Using overnight polysomnography, we measured spindle density in 48 participants. "
        "Results show that spindle density predicts recall of negative items with 31% higher accuracy. "
        "A limitation is the correlational design; further research should manipulate sleep architecture.",
        2019, 198,
    ),
    (
        "Sleep loss and hippocampal spine density in mice",
        "Five hours of sleep deprivation decreases dendritic spine numbers selectively in area CA1. "
        "We used a gentle handling protocol and three-dimensional electron microscopy. "
        "Sleep-deprived animals showed a significant reduction of spine density compared with controls. "
        "It remains unclear whether these structural changes recover after recovery sleep.",
        2022, 87,
    ),
    (
        "Slow-wave sleep and declarative memory in ageing",
        "Ageing is associated with reduced slow-wave activity and poorer declarative memory. "
        "We ran a randomized trial of acoustic slow-wave enhancement in 60 older adults. "
        "The intervention improved overnight retention by 18% relative to sham stimulation. "
        "Future studies should test whether gains persist over months.",
        2023, 54,
    ),
    (
        "Replay, schema and the systems consolidation account",
        "Systems consolidation theory posits a gradual transfer of memories to neocortex. "
        "We combine intracranial recordings with targeted memory reactivation. "
        "Our findings indicate that schema-consistent material integrates faster during sleep. "
        "One limitation is the small sample; replication in larger cohorts is required.",
        2020, 305,
    ),
]


def fake_records():
    records = []
    for i, (title, abstract, year, cites) in enumerate(ABSTRACTS):
        records.append({
            "source_db": "OpenAlex" if i % 2 == 0 else "OpenAlex + PubMed",
            "ext_id": f"W{i}",
            "title": title,
            "year": year,
            "authors": [f"Author{i} Smith", f"Co{i} Doe"],
            "venue": "Journal of Sleep Research",
            "doi": f"10.1000/test.{i}",
            "url": f"https://doi.org/10.1000/test.{i}",
            "abstract": abstract,
            "citations": cites,
            "relevance": 1.0 - i * 0.1,
            "score": 1.0 - i * 0.05,
            "pdf": None,
            "kind": "article",
        })
    return records


def test_review_structure():
    review = build_review("sleep and memory consolidation", fake_records())
    assert review["stats"]["n_sources"] == len(ABSTRACTS)
    headings = [s["heading"] for s in review["sections"]]
    assert "Cadrage du corpus" in headings
    assert any(s["kind"] == "gaps" for s in review["sections"])
    assert review["themes"], "au moins un axe thématique"
    valid_numbers = {s["n"] for s in review["sources"]}
    for sec in review["sections"]:
        for ev in sec["evidence"]:
            assert ev["text"], "extrait non vide"
            assert set(ev["cites"]) <= valid_numbers, "citation hors corpus"
    total_ev = sum(len(s["evidence"]) for s in review["sections"])
    assert total_ev >= 5


def test_exports():
    review = build_review("sleep and memory consolidation", fake_records())
    docx = exports.review_to_docx(review)
    pptx = exports.review_to_pptx(review)
    assert docx[:2] == b"PK" and len(docx) > 8000
    assert pptx[:2] == b"PK" and len(pptx) > 10000

    from docx import Document
    from pptx import Presentation

    doc = Document(io.BytesIO(docx))
    assert len(doc.paragraphs) > 10
    prs = Presentation(io.BytesIO(pptx))
    assert len(prs.slides) >= 6

    bib = exports.sources_to_bibtex(review["sources"])
    assert bib.count("@") == len(review["sources"])
    ris = exports.sources_to_ris(review["sources"])
    assert ris.count("TY  - JOUR") == len(review["sources"])
    csv_bytes = exports.sources_to_csv(review["sources"])
    assert csv_bytes.decode("utf-8-sig").startswith("n,title")
    md = exports.review_to_markdown(review)
    assert md.startswith("# ")


def test_figures_are_svg():
    review = build_review("sleep and memory consolidation", fake_records())
    svg = figure.thematic_map(review)
    assert svg.startswith("<svg") and svg.rstrip().endswith("</svg>")
    assert "Carte thématique" in svg
    timeline = figure.timeline(review)
    assert timeline.startswith("<svg") and timeline.rstrip().endswith("</svg>")


def test_proposal():
    review = build_review("sleep and memory consolidation", fake_records())
    proposal = build_proposal("sleep and memory consolidation", review)
    assert [s["heading"] for s in proposal["sections"]][0] == "Résumé exécutif"
    docx = proposal_to_docx(proposal)
    assert docx[:2] == b"PK"


def test_tools():
    text = (
        "Il est important de noter que la consolidation mnésique dépend du sommeil. "
        "De plus, plusieurs études montrent un effet de la privation. "
        "En outre, il convient de souligner que les mécanismes demeurent flous. "
        "En conclusion, il est crucial de poursuivre les recherches sur ce sujet essentiel."
    )
    s = tools.summarize(text)
    assert s["stats"]["summary_words"] <= s["stats"]["words"]
    h = tools.humanize(text)
    assert "il est important de noter" not in h["text"].lower()
    assert h["n_changes"] >= 2
    d = tools.detect(text)
    assert 0 <= d["score"] <= 100
    o = tools.outline(text)
    assert o["sections"]


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("ok", name)
