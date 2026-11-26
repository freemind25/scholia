"""Validation du sujet et de la lacune de recherche.

Le mode ne « déclare » pas une lacune : il la mesure, sur trois signaux
observables du corpus (lacunes déclarées par les auteurs, saturation des axes,
fraîcheur de la littérature) puis produit un verdict explicite.
"""
from __future__ import annotations

import re
from typing import Any

from . import synth

GAP_MARKERS = re.compile(
    r"(remains? (unclear|unknown|poorly understood)|has not been (studied|examined|established)|"
    r"no stud(y|ies) (has|have)|little is known|further (research|work|studies) (is|are) (needed|required)|"
    r"future (work|research) should|it remains to|we still (do not|don't) know|"
    r"reste (à|encore) (déterminer|inconnu)|n'a pas (été|encore) été (étudié|établi)|"
    r"on ne sait pas|manque de données|lacune|aucune étude)",
    re.I,
)


def _gap_sentences(review: dict[str, Any], limit: int = 6) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for src in review.get("sources") or []:
        abstract = src.get("abstract") or ""
        for sentence in re.split(r"(?<=[.!?])\s+", abstract):
            if GAP_MARKERS.search(sentence) and len(sentence) > 40:
                out.append({"text": sentence.strip()[:280], "cites": [src["n"]], "db": src.get("source_db")})
                break
        if len(out) >= limit:
            break
    return out


def assess(review: dict[str, Any], query: str) -> dict[str, Any]:
    st = review["stats"]
    themes = review["themes"]
    gaps = _gap_sentences(review)
    declared = len(gaps)

    years = [s.get("year") for s in (review.get("sources") or []) if s.get("year")]
    recent_share = (sum(1 for y in years if y >= max(years) - 2) / max(1, len(years))) if years else 0
    sizes = [t["size"] for t in themes] or [0]
    balance = min(sizes) / max(1, max(sizes))  # 1 = axes équilibrés, 0 = un axe écrase

    score = 0
    score += 35 if declared >= 3 else 20 if declared >= 1 else 0
    score += 30 if recent_share >= 0.35 else 20 if recent_share >= 0.15 else 8
    score += 20 if len(themes) >= 3 else 10
    score += 15 if balance >= 0.5 else 7
    score = min(100, score)

    verdict = ("Lacune documentée — le sujet est publiable en l'état"
               if declared >= 3 and score >= 65 else
               "Lacune plausible — à confirmer par une recherche systématique"
               if declared >= 1 else
               "Lacune non démontrée — le corpus ne déclare pas de manque explicite")

    statement = (
        f"Sur {st['n_sources']} travaux lus ({st['year_min']}–{st['year_max']}), "
        f"{declared} déclarent explicitement qu'une question reste ouverte. "
        f"Les axes « {themes[0]['label']} » ({themes[0]['size']} travaux) et "
        f"« {themes[-1]['label']} » ({themes[-1]['size']} travaux) sont "
        + ("équilibrés" if balance >= 0.5 else "très déséquilibrés")
        + f" ; {recent_share * 100:.0f} % du corpus date des trois dernières années."
    )

    next_studies = [
        f"Étude de validation sur l'axe « {t['label']} » — {t['size']} travaux seulement, "
        f"{t['mean_citations']:.0f} citations en moyenne."
        for t in sorted(themes, key=lambda t: t["size"])[:2]
    ]
    next_studies.append(
        "Revue systématique avec protocole enregistré (PRISMA) : le corpus actuel est une recherche "
        "fédérée, sans critères d'inclusion formalisés."
    )

    tables = [{
        "heading": "Signaux de lacune",
        "columns": ["Signal", "Mesure", "Lecture"],
        "rows": [
            ["Lacunes déclarées par les auteurs", f"{declared} extraits",
             "fort" if declared >= 3 else "faible" if declared >= 1 else "nul"],
            ["Fraîcheur du corpus", f"{recent_share * 100:.0f} % (3 dernières années)",
             "actif" if recent_share >= 0.35 else "en ralentissement"],
            ["Équilibre des axes", f"{balance:.2f}",
             "équilibré" if balance >= 0.5 else "concentré"],
            ["Volume", f"{st['n_sources']} sources", "suffisant" if st["n_sources"] >= 20 else "mince"],
            ["Score de maturité", f"{score}/100", verdict.split(" — ")[0]],
        ],
    }]

    return {
        "title": f"Lacune de recherche — {query}",
        "lead": statement,
        "sections": [
            {"heading": "Verdict", "paragraphs": [verdict, statement]},
            {"heading": "Ce que les auteurs déclarent",
             "paragraphs": synth.paras(review, "gaps", 1),
             "evidence": gaps or
             [{"text": "Aucune phrase de lacune détectée dans les abstracts lus.", "cites": []}]},
            {"heading": "Études à mener en priorité", "bullets": next_studies},
        ],
        "extras": {"kind": "plain", "verdict": verdict, "score": score, "tables": tables},
        "references": review.get("sources", [])[:6],
    }
