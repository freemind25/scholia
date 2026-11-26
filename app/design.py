"""Design de recherche et plan d'analyse, dérivés du corpus.

Les recommandations sont des règles explicites appliquées aux marqueurs réellement
présents dans les abstracts (protocoles, tests statistiques, tailles d'échantillon),
et chaque proposition renvoie aux extraits qui la motivent.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

from . import synth

DESIGNS = [
    ("Essai contrôlé randomisé", [r"\brandomi[sz]", r"\bessai (contrôlé|randomisé)", r"\bRCT\b", r"\bplacebo\b", r"\bdouble[- ]blind\b", r"\baveugle\b"]),
    ("Cohorte / suivi longitudinal", [r"\bcohort\b", r"\blongitudinal", r"\bfollow[- ]up\b", r"\bprospective\b", r"\bsuivi\b"]),
    ("Étude transversale / observationnelle", [r"\bcross[- ]sectional\b", r"\bobservational\b", r"\bquestionnaire\b", r"\benquête\b", r"\btransversal"]),
    ("Étude cas-témoins", [r"\bcase[- ]control\b", r"\bcas[- ]témoins?\b"]),
    ("Travail computationnel / banc d'essai", [r"\bbenchmark\b", r"\bdataset\b", r"\bmodel\b", r"\bsimulation\b", r"\barchitecture\b", r"\balgorithme\b"]),
    ("Étude qualitative / entretiens", [r"\bqualitative\b", r"\binterview", r"\bentretien", r"\bfocus group\b", r"\bthématique\b"]),
]

TESTS = [
    ("Corrélation (r de Pearson / Spearman)", [r"\bcorrelat", r"\br\s*=\s*[-−]?\d", r"\bspearman\b"]),
    ("Test t / comparaison de moyennes", [r"\bt[- ]test\b", r"\btest t\b", r"\banova\b", r"\bcomparison of means\b"]),
    ("Régression (linéaire, logistique, mixte)", [r"\bregression\b", r"\brégression\b", r"\blinear model\b", r"\bmixed[- ]effects?\b", r"\blogistic\b"]),
    ("Analyse de survie", [r"\bsurvival\b", r"\bkaplan[- ]meier\b", r"\bhazard ratio\b", r"\bsurvie\b"]),
    ("Classification / métriques ML (AUC, F1)", [r"\bauc\b", r"\bf1\b", r"\baccuracy\b", r"\bprecision\b", r"\brecall\b"]),
    ("Méta-analyse / taille d'effet", [r"\bmeta[- ]analy", r"\bméta[- ]analy", r"\beffect size\b", r"\bhedges\b", r"\bcohen\b"]),
]


def _count_markers(texts: list[str], patterns: list[str]) -> int:
    hits = 0
    for pattern in patterns:
        if any(re.search(pattern, t, re.I) for t in texts):
            hits += 1
    return hits


def _sample_sizes(text: str) -> list[int]:
    out = []
    for match in re.finditer(r"\bn\s*=\s*(\d{1,6})", text, re.I):
        out.append(int(match.group(1)))
    for match in re.finditer(r"\b(\d{2,6})\s*(participants?|patients?|sujets?|samples?|subjects?)", text, re.I):
        out.append(int(match.group(1)))
    return [n for n in out if 1 < n < 5_000_000]


def plan(review: dict[str, Any], query: str) -> dict[str, Any]:
    sources = review.get("sources") or []
    st = review["stats"]
    texts = [f"{s.get('title') or ''}. {s.get('abstract') or ''}" for s in sources]
    joined = " ".join(texts)

    ranked_designs = sorted(
        ((name, _count_markers(texts, pats)) for name, pats in DESIGNS),
        key=lambda kv: kv[1], reverse=True,
    )
    designs = [(n, c) for n, c in ranked_designs if c > 0][:3]
    ranked_tests = sorted(
        ((name, _count_markers(texts, pats)) for name, pats in TESTS),
        key=lambda kv: kv[1], reverse=True,
    )
    tests = [(n, c) for n, c in ranked_tests if c > 0][:4]

    sizes = sorted(_sample_sizes(joined))
    size_hint = (f"{sizes[0]} à {sizes[-1]} (médiane {sizes[len(sizes) // 2]})" if sizes else "non documentée dans le corpus")

    gaps_sec = next((s for s in review["sections"] if s.get("kind") == "gaps"), {})
    methods_sec = next((s for s in review["sections"] if s.get("kind") == "methods"), {})
    results_sec = next((s for s in review["sections"] if s.get("kind") == "results"), {})

    primary = designs[0][0] if designs else "Étude observationnelle exploratoire"
    themes = [t["label"] for t in review["themes"]]

    tables = [
        {
            "heading": "Designs présents dans le corpus",
            "columns": ["Design", "Marqueurs détectés"],
            "rows": [[n, c] for n, c in ranked_designs[:5]],
        },
        {
            "heading": "Plans d'analyse rencontrés",
            "columns": ["Analyse", "Occurrences"],
            "rows": [[n, c] for n, c in ranked_tests[:5]] or [["—", 0]],
        },
        {
            "heading": "Calendrier proposé",
            "columns": ["Phase", "Durée", "Livrable"],
            "rows": [
                ["M1–M3", "3 mois", "Protocole, pré-enregistrement, comité d'éthique"],
                ["M4–M9", "6 mois", "Collecte / constitution du jeu de données"],
                ["M10–M15", "6 mois", "Analyse, robustesse, reproductibilité (code + données)"],
                ["M16–M18", "3 mois", "Manuscrit, dépôt des données, diffusion"],
            ],
        },
    ]

    return {
        "title": f"Design de recherche et plan d'analyse — {query}",
        "lead": (f"Design recommandé : {primary}. La recommandation découle des protocoles "
                 f"majoritairement employés dans les {st['n_sources']} travaux lus."),
        "sections": [
            {
                "heading": "Design recommandé",
                "paragraphs": [
                    f"{primary} — {designs[0][1] if designs else 0} marqueurs distincts dans le corpus.",
                    "Les alternatives présentes dans la littérature : "
                    + (", ".join(f"{n} ({c})" for n, c in designs[1:]) or "aucune autre identifiable")
                    + ".",
                ] + synth.paras(review, "methods", 1)[:1] + [
                ],
                "evidence": (methods_sec.get("evidence") or [])[:2],
            },
            {
                "heading": "Population et échantillon",
                "bullets": [
                    f"Tailles d'échantillon évoquées dans le corpus : {size_hint}.",
                    "Critères d'inclusion à expliciter (âge, comorbidités, site de recrutement).",
                    "Prévoir la puissance a priori sur l'effet minimal jugé utile.",
                ],
            },
            {
                "heading": "Plan d'analyse",
                "paragraphs": synth.paras(review, "results", 1),
                "bullets": ([f"{n} — {c} marqueurs dans le corpus" for n, c in tests]
                            or ["Aucun test statistique nommé dans les abstracts : à définir explicitement."])
                + [
                    "Pré-spécifier l'analyse principale et les analyses de sensibilité.",
                    "Rapporter tailles d'effet et intervalles de confiance, pas seulement les p-values.",
                ],
                "evidence": (results_sec.get("evidence") or [])[:2],
            },
            {
                "heading": "Risques et parades",
                "bullets": [
                    "Biais de sélection — tirage documenté, comparaison des inclus / exclus.",
                    "Sur-interprétation causale — formuler les objectifs en termes associatifs si le design est observationnel.",
                    "Dérive d'analyse — pré-enregistrement du plan avant collecte.",
                ],
                "evidence": (gaps_sec.get("evidence") or [])[:2],
            },
        ],
        "extras": {"kind": "plain", "design": primary, "themes": themes, "tables": tables},
        "references": sources[:6],
    }
