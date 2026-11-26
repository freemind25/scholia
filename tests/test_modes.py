"""Tests des sept modes ajoutés (poster, pairs, manuscrit, données, lacune, design, polissage).

Aucun réseau : la revue de référence est construite à partir de notices synthétiques.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import datalab, design, gap, manuscript, peer, polish, poster  # noqa: E402
from app.review import build_review  # noqa: E402

ABSTRACTS = [
    ("Sleep spindles predict overnight memory consolidation in adults",
     "Sleep spindles are oscillatory bursts of non-rapid eye movement sleep. We recorded polysomnography "
     "in n = 64 participants with a validated protocol and procedure. Spindle density correlated with "
     "retention (r = 0.41, p < 0.01). However, the design is correlational and this is a limitation. "
     "Future work should manipulate spindles directly, as it remains unclear which parameter matters.",
     2021, 412, "PubMed"),
    ("Spindle density and hippocampal replay coupling",
     "Spindle density was associated with hippocampal reactivation in 41 participants. The study used a "
     "randomized stimulation protocol with a control condition. Data are available on github. Results show "
     "a 23% improvement after stimulation, IC 95 [0.11, 0.35]. However, it remains unclear whether the "
     "effect persists after one night of sleep.",
     2022, 208, "OpenAlex"),
    ("Slow oscillations coordinate cortical reactivation during sleep",
     "Slow oscillations group spindles and drive cortical reactivation. In a cohort of 128 participants "
     "we measured overnight retention with a paired-associate task. Regression models showed that slow "
     "wave amplitude explained 12% of variance. Limitations include the observational design and the "
     "absence of a sham condition; future research should test causality.",
     2023, 96, "OpenAlex"),
    ("Targeted memory reactivation with spindle-timed stimulation",
     "We tested whether closed-loop auditory stimulation timed to spindles improves retention. The sample "
     "included 52 participants in a double-blind randomized design. Accuracy improved by 18% (p < 0.05). "
     "No study has yet examined long-term retention beyond one week.",
     2024, 44, "arXiv"),
    ("Spindle detection algorithms: a benchmark",
     "Automatic spindle detection remains heterogenous. This benchmark compares six detectors on a common "
     "dataset of 90 recordings. F1 scores ranged from 0.52 to 0.81. Limitations: single scoring centre, "
     "no external validation. Code is available on zenodo.",
     2020, 133, "arXiv"),
    ("Sleep and memory in schizophrenia: a systematic review",
     "Patients with schizophrenia show reduced spindle density. The review covers 37 studies and reports "
     "consistent deficits. However, few studies control for medication. Ethics approval was not required "
     "for this review of published data.",
     2019, 301, "PubMed"),
]


def _review():
    records = []
    for i, (title, abstract, year, cites, db) in enumerate(ABSTRACTS, 1):
        records.append({
            "title": title, "abstract": abstract, "year": year, "citations": cites,
            "source_db": db, "authors": ["A. Martin", "B. Lopez"], "venue": f"Journal {i}",
            "doi": f"10.1000/test.{i}", "url": f"https://doi.org/10.1000/test.{i}",
            "score": 1.0 - i / 10, "relevance": 1.0 - i / 10, "kind": "article", "ext_id": f"x{i}", "pdf": None,
        })
    return build_review("sleep spindles and memory consolidation", records)


def test_poster_svg_and_png():
    review = _review()
    layout = poster.build_poster(review, "sleep spindles and memory consolidation")
    assert len(layout["columns"]) == 3
    svg = poster.to_svg(layout)
    assert svg.startswith("<svg") and "Problème et contribution" in svg
    png = poster.to_png(layout, scale=0.25)
    assert png[:8] == b"\x89PNG\r\n\x1a\n" and len(png) > 5000


def test_peer_grid_scoring():
    rich = (
        "We test whether spindle density predicts retention. Previous studies [1] report a link. "
        "We recorded polysomnography in n = 64 participants with a validated protocol and procedure, "
        "randomized across two nights. Spindle density correlated with recall (r = 0.41, p < 0.01, "
        "IC 95 [0.18, 0.61], écart-type 0.2). However, the design is correlational: a limitation. "
        "Data are available on github and code is available on zenodo. Ethics approval was given by "
        "the local IRB with written consent. References: [1] Smith 2019."
    )
    poor = "This paper talks about sleep. It is interesting."
    good = peer.simulate(rich)
    bad = peer.simulate(poor)
    assert good["extras"]["score"] > bad["extras"]["score"]
    assert good["extras"]["counts"]["ok"] >= 5
    assert bad["extras"]["counts"]["missing"] >= 5
    assert good["extras"]["recommendation"] in {"Révisions mineures", "Révisions majeures"}
    assert len(good["extras"]["tables"][0]["rows"]) == 9


def test_polish_removes_fillers_and_splits():
    text = ("Il est important de noter que cette étude examine les sédiments, et un certain nombre de "
            "mesures ont été réalisées dans le cadre de trois campagnes successives, afin de caractériser "
            "les bassins versants urbanisés qui présentent des concentrations croissantes en particules "
            "fines le long du gradient amont-aval du système fluvial étudié.")
    out = polish.polish(text)
    polished = out["extras"]["text"]
    assert "il est important de noter" not in polished.lower()
    assert "dans le cadre de" not in polished.lower()
    assert "afin de" not in polished.lower()
    assert out["extras"]["metrics"]["phrases"][1] > out["extras"]["metrics"]["phrases"][0]
    assert out["extras"]["changes"]


def test_manuscript_imrad_order():
    review = _review()
    rep = manuscript.compose(review, "sleep spindles and memory consolidation")
    headings = [s["heading"] for s in rep["sections"]]
    assert headings[0] == "Résumé"
    assert headings[1].startswith("1. Introduction")
    assert any("Méthode" in h for h in headings)
    assert any("Résultats" in h for h in headings)
    assert any("Discussion" in h for h in headings)
    assert any("Limites" in h for h in headings)
    assert rep["references"]


def test_datalab_stats_and_charts():
    review = _review()
    rep = datalab.analyse(review, "sleep spindles")
    assert len(rep["extras"]["tables"]) >= 4
    assert any("Citations — médiane" in row[0] for row in rep["extras"]["tables"][0]["rows"])
    for build in (datalab.year_chart, datalab.database_chart, datalab.citations_chart):
        svg = build(review)
        assert svg.startswith("<svg") and "</svg>" in svg
    csv_text = datalab.sources_csv(review).decode("utf-8")
    assert csv_text.splitlines()[0].startswith("n,titre,annee")
    assert len(csv_text.splitlines()) == len(review["sources"]) + 1


def test_gap_verdict():
    rep = gap.assess(_review(), "sleep spindles")
    assert rep["extras"]["verdict"].startswith(("Lacune documentée", "Lacune plausible", "Lacune non démontrée"))
    assert 0 <= rep["extras"]["score"] <= 100
    assert any("lacune" in s["heading"].lower() or "verdict" in s["heading"].lower() for s in rep["sections"])


def test_design_plan():
    rep = design.plan(_review(), "sleep spindles")
    assert rep["extras"]["design"]
    assert any(t["heading"] == "Calendrier proposé" for t in rep["extras"]["tables"])
    assert any("échantillon" in b.lower() for s in rep["sections"] for b in s.get("bullets", []))
