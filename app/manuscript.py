"""Composition de manuscrit : assemblage IMRaD à partir de la revue rédigée.

Le texte n'est pas recomposé à partir de zéro : il reprend les paragraphes déjà
écrits et sourcés par la revue (`app/synth.py`), les redistribue selon le plan
IMRaD et conserve les numéros de citation. Les affirmations générales sont
calculées sur le corpus ; quand un élément n'est pas démontrable (mesure des
désaccords, par exemple), il est présenté comme une limite de la revue et non
comme un résultat.
"""
from __future__ import annotations

from typing import Any


def _sec(review: dict[str, Any], kind: str) -> dict[str, Any]:
    return next((s for s in review["sections"] if s.get("kind") == kind), {})


def _paras(review: dict[str, Any], kind: str) -> list[str]:
    return [p for p in (_sec(review, kind).get("paragraphs") or []) if p]


def compose(review: dict[str, Any], query: str) -> dict[str, Any]:
    st = review["stats"]
    themes = review["themes"]
    intro = _sec(review, "intro")
    methods = _sec(review, "methods")
    results = _sec(review, "results")
    gaps = _sec(review, "gaps")
    thesis = _sec(review, "synthesis")
    theme_sections = [s for s in review["sections"] if s.get("kind") == "theme"]

    labels = [t["label"] for t in themes]
    joined = (", ".join(labels[:-1]) + " et " + labels[-1]) if len(labels) > 1 else (labels[0] if labels else "—")
    biggest = max(themes, key=lambda t: t["size"]) if themes else None
    prose_words = st.get("prose_words") or 0

    abstract = (
        f"Contexte — {query} fait l'objet de {st['n_sources']} publications indexées entre "
        f"{st['year_min']} et {st['year_max']}, cumulant {st['total_citations']} citations. "
        f"Objectif — cartographier cette littérature, en restituer les propositions et en dégager les "
        f"lacunes explicitement formulées par les auteurs. "
        f"Méthode — recherche fédérée ({', '.join(st.get('databases', {})) or 'OpenAlex, arXiv, PubMed'}), "
        f"lecture des abstracts, regroupement en {st['n_themes']} axes et rédaction sourcée : chaque énoncé "
        f"propositionnel porte le numéro de sa notice. "
        f"Résultats — la production s'organise autour de {joined}"
        + (f", l'axe « {biggest['label']} » étant le plus fourni ({biggest['size']} travaux)" if biggest else "")
        + ". "
        f"Conclusion — le manuscrit restitue les acquis du corpus, en signale les points de désaccord et "
        f"reprend les questions laissées ouvertes, sans leur substituer de conclusion propre."
    )

    intro_paras = _paras(review, "intro")
    methods_paras = _paras(review, "methods")
    results_paras = _paras(review, "results")
    gaps_paras = _paras(review, "gaps")
    thesis_paras = _paras(review, "synthesis")

    sections: list[dict[str, Any]] = [
        {"heading": "Résumé", "paragraphs": [abstract]},
        {
            "heading": "1. Introduction",
            "paragraphs": intro_paras or [
                f"La littérature consacrée à « {query} » rassemble {st['n_sources']} travaux sur la période "
                f"{st['year_min']}–{st['year_max']}, répartis en {st['n_themes']} axes ({joined})."
            ],
            "evidence": (intro.get("evidence") or [])[:2],
        },
        {
            "heading": "2. Méthode",
            "paragraphs": [
                "Le corpus a été constitué par interrogation fédérée "
                f"({', '.join(st.get('databases', {})) or 'OpenAlex, arXiv, PubMed'}) : "
                f"{st['n_retrieved']} notices récupérées, {st['n_with_abstract']} disposant d'un résumé "
                f"exploitable, {st['n_sources']} retenues après lecture. Les notices sont regroupées par "
                "recouvrement lexical (TF-IDF), puis chaque axe est rédigé à partir des extraits verbatim "
                "qui le caractérisent ; les paragraphes du manuscrit reprennent cette rédaction, et chaque "
                "énoncé propositionnel conserve le numéro de sa notice."
            ]
            + methods_paras,
            "evidence": (methods.get("evidence") or [])[:2],
        },
    ]

    for i, theme in enumerate(theme_sections[:4], 1):
        body = [p for p in (theme.get("paragraphs") or []) if p]
        if not body:
            continue
        sections.append({
            "heading": f"3.{i} Axe — {theme['heading']}",
            "paragraphs": body,
            "evidence": (theme.get("evidence") or [])[:2],
        })

    sections.append({
        "heading": "4. Résultats transversaux",
        "paragraphs": results_paras or [
            "Les résumés du corpus ne permettent pas d'agréger les résultats chiffrés ; cette section "
            "se limite donc aux énoncés rapportés dans les extraits."
        ],
        "evidence": (results.get("evidence") or [])[:3],
    })

    discussion = thesis_paras[:2] or []
    discussion.append(
        "Ce que le corpus ne permet pas de trancher doit être dit : les désaccords entre travaux ne sont "
        "pas mesurables à partir des seuls résumés, et la revue ne prétend pas les arbitrer."
    )
    sections.append({
        "heading": "5. Discussion",
        "paragraphs": discussion,
        "evidence": (results.get("evidence") or [])[2:4],
    })

    sections.append({
        "heading": "6. Limites",
        "paragraphs": gaps_paras + [
            "Aux limites déclarées par les auteurs s'ajoutent celles de cette revue : travail fondé sur "
            "les résumés et non sur les textes intégraux de tous les travaux, recherche fédérée sans "
            "critères d'inclusion formalisés (PRISMA), couverture bornée aux bases interrogées "
            f"({', '.join(st.get('databases', {})) or 'OpenAlex, arXiv, PubMed'}), et absence de "
            "double codage des extraits."
        ],
        "evidence": (gaps.get("evidence") or [])[:2],
    })

    conclusion = []
    if thesis_paras:
        conclusion.append(thesis_paras[-1])
    conclusion.append(
        f"Le manuscrit fournit une base de travail citable : {prose_words} mots rédigés, "
        f"{st['n_sources']} notices numérotées, chaque énoncé propositionnel rattaché à sa source. "
        "Les affirmations générales y sont calculées sur le corpus ; ce qui n'est pas démontrable est "
        "présenté comme une limite, jamais comme un résultat."
    )
    sections.append({"heading": "7. Conclusion", "paragraphs": conclusion})

    return {
        "title": f"Manuscrit — {query}",
        "lead": "Assemblage IMRaD de la revue rédigée ; chaque section conserve ses citations.",
        "sections": sections,
        "extras": {"kind": "plain", "tables": []},
        "references": review.get("sources") or [],
    }
