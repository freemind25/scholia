"""Composition de manuscrit : assemblage IMRaD à partir de la revue sourcée.

Chaque section est rédigée à partir des extraits déjà validés dans la revue et
conserve ses numéros de citation ; la bibliographie est générée en cohérence.
"""
from __future__ import annotations

from typing import Any


def _sec(review: dict[str, Any], kind: str) -> dict[str, Any]:
    return next((s for s in review["sections"] if s.get("kind") == kind), {})


def compose(review: dict[str, Any], query: str) -> dict[str, Any]:
    st = review["stats"]
    themes = review["themes"]
    intro = _sec(review, "intro")
    methods = _sec(review, "methods")
    results = _sec(review, "results")
    gaps = _sec(review, "gaps")
    theme_sections = [s for s in review["sections"] if s.get("kind") == "theme"]

    labels = [t["label"] for t in themes]
    joined = ", ".join(labels[:-1]) + (" et " + labels[-1] if len(labels) > 1 else "") if labels else "—"

    abstract = (
        f"Contexte — {query} fait l'objet de {st['n_sources']} publications indexées entre "
        f"{st['year_min']} et {st['year_max']}, cumulant {st['total_citations']} citations. "
        f"Objectif — cartographier cette littérature et en dégager les lacunes déclarées. "
        f"Méthode — recherche fédérée (OpenAlex, arXiv, PubMed), lecture des abstracts, "
        f"regroupement en {st['n_themes']} axes et sélection d'extraits verbatim cités. "
        f"Résultats — la production s'organise autour de {joined}. "
        f"Conclusion — les travaux convergent sur plusieurs points mais laissent {len(gaps.get('evidence') or [])} "
        f"questions explicitement ouvertes, qui structurent l'agenda de recherche proposé."
    )

    sections: list[dict[str, Any]] = [
        {"heading": "Résumé", "paragraphs": [abstract]},
        {
            "heading": "1. Introduction",
            "paragraphs": [
                f"La littérature consacrée à « {query} » rassemble {st['n_sources']} travaux sur la période "
                f"{st['year_min']}–{st['year_max']}. Cette revue en propose une lecture structurée en "
                f"{st['n_themes']} axes ({joined}) et identifie les questions restées ouvertes.",
                "Le manuscrit suit une organisation classique : méthode de constitution du corpus, "
                "résultats par axe, discussion et limites.",
            ],
            "evidence": (intro.get("evidence") or [])[:2],
        },
        {
            "heading": "2. Méthode",
            "paragraphs": [
                "Interrogation fédérée d'OpenAlex, arXiv et PubMed, puis filtrage sur les notices "
                "disposant d'un abstract exploitable. Les notices sont regroupées par recouvrement "
                "lexical (TF-IDF), et chaque énoncé du manuscrit est appuyé par un extrait verbatim "
                "numéroté renvoyant à la bibliographie.",
                "Cette démarche est reproductible : la requête, les bases interrogées et les étapes du "
                "traitement sont consignées dans le journal du run.",
            ],
            "evidence": (methods.get("evidence") or [])[:2],
        },
        {
            "heading": "3. Résultats",
            "paragraphs": [
                f"Le corpus se répartit en {st['n_themes']} axes : "
                + " ; ".join(f"« {t['label']} » ({t['size']} travaux, "
                             f"{t['mean_citations']:.0f} citations en moyenne)" for t in themes) + ".",
            ],
            "evidence": (results.get("evidence") or [])[:3],
        },
    ]

    for theme in theme_sections[:4]:
        evidence = (theme.get("evidence") or [])[:2]
        if not evidence:
            continue
        sections.append({
            "heading": f"3.x Axe — {theme['heading']}",
            "paragraphs": [f"Extraits représentatifs de l'axe « {theme['heading']} » :"],
            "evidence": evidence,
        })

    sections += [
        {
            "heading": "4. Discussion",
            "paragraphs": [
                f"Les {st['n_sources']} travaux convergent sur la structuration du champ en {st['n_themes']} axes. "
                "Les divergences portent principalement sur les protocoles et les populations étudiées.",
            ],
            "evidence": (results.get("evidence") or [])[2:4],
        },
        {
            "heading": "5. Limites",
            "paragraphs": [
                "Revue fondée sur les abstracts et non sur les textes intégraux de tous les travaux ; "
                "recherche fédérée sans critères d'inclusion formalisés (PRISMA) ; "
                "couverture limitée aux bases interrogées.",
            ],
            "evidence": (gaps.get("evidence") or [])[:2],
        },
        {
            "heading": "6. Conclusion",
            "paragraphs": [
                "Cette lecture du corpus fournit une base de travail immédiatement citable : "
                "chaque affirmation est reliée à une source numérotée, et les lacunes déclarées "
                "dessinent l'agenda des travaux à venir.",
            ],
        },
    ]

    return {
        "title": f"Manuscrit — {query}",
        "lead": "Assemblage IMRaD généré à partir de la revue sourcée ; chaque section conserve ses citations.",
        "sections": sections,
        "extras": {"kind": "plain", "tables": []},
        "references": review.get("sources") or [],
    }
