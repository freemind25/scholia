"""Évaluation par les pairs simulée : grille de lecture déterministe.

Aucun modèle de langage : chaque critère est détecté par marqueurs lexicaux et
justifié par une citation du manuscrit. Le résultat est une recommandation
argumentée, pas une note d'acceptation.
"""
from __future__ import annotations

import re
from collections import Counter
from typing import Any

SENT_SPLIT = re.compile(r"(?<=[.!?])\s+")

CRITERIA: list[dict[str, Any]] = [
    {
        "name": "Question de recherche explicite",
        "markers": [r"\bnous (testons|examinons|évaluons|proposons)\b", r"\bwe (test|examine|evaluate|investigate|propose)\b",
                    r"\baim of this (study|paper|work)\b", r"\bobjectif de (cette|cette étude)\b",
                    r"\bhypoth\w+", r"\bhypothes\w+"],
        "advice": "Formuler la question en une phrase, avant la méthode.",
    },
    {
        "name": "Ancrage dans la littérature",
        "markers": [r"\[\d+\]", r"\(\d{4}\)", r"\bprécédents? travaux\b", r"\bprevious (work|studies)\b",
                    r"\bliterature\b", r"\bétat de l'art\b"],
        "advice": "Situer explicitement le travail par rapport à au moins trois références.",
    },
    {
        "name": "Méthode reproductible",
        "markers": [r"\bparticipants?\b", r"\bn\s*=\s*\d+", r"\béchantillon\b", r"\bsample\b",
                    r"\bprotocole\b", r"\bprotocol\b", r"\bprocédure\b", r"\bprocedure\b",
                    r"\binstrument\b", r"\bappareil\b", r"\bmatériel\b", r"\brandomi[sz]"],
        "advice": "Décrire échantillon, instrument, procédure et conditions d'acquisition.",
    },
    {
        "name": "Résultats quantifiés",
        "markers": [r"\d+\s*%", r"\br\s*=\s*[-−]?\d", r"\bp\s*[<>=]", r"\bmoyenne\b", r"\bmean\b",
                    r"\bIC\s*95\b", r"\bAUC\b", r"\bF1\b", r"\bd\s*=\s*\d"],
        "advice": "Chiffrer les résultats (taille d'effet, intervalle) plutôt que les qualifier.",
    },
    {
        "name": "Incertitude et variabilité",
        "markers": [r"±", r"\bécart[- ]type\b", r"\bstandard deviation\b", r"\bintervalle de confiance\b",
                    r"\bconfidence interval\b", r"\bIC\s*95\b", r"\bvariabilité\b", r"\bvariance\b"],
        "advice": "Accompagner chaque estimation de sa variabilité.",
    },
    {
        "name": "Limites déclarées",
        "markers": [r"\blimitation", r"\bcaveat", r"\bcependant\b", r"\btoutefois\b", r"\bhowever\b",
                    r"\bbiais\b", r"\bbias\b"],
        "advice": "Ajouter une section « Limites » distincte, avec les biais anticipés.",
    },
    {
        "name": "Données et code disponibles",
        "markers": [r"\bgithub\b", r"\bosf\b", r"\bzenodo\b", r"\bdata availability\b",
                    r"\bcode (is )?available\b", r"\bdonnées (sont )?disponibles\b", r"\bdépôt\b"],
        "advice": "Indiquer où trouver données et code (dépôt, identifiant, version).",
    },
    {
        "name": "Éthique et consentement",
        "markers": [r"\bethic", r"\béthique\b", r"\bconsentement\b", r"\bconsent\b", r"\bIRB\b",
                    r"\bcomité d'éthique\b", r"\bapprobation\b"],
        "advice": "Mentionner l'approbation du comité d'éthique et le consentement.",
    },
    {
        "name": "Bibliographie structurée",
        "markers": [r"\breferences\b", r"\bréférences\b", r"\bbibliograph", r"\[\d+\]"],
        "advice": "Fournir une liste de références complète et homogène.",
    },
]


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in SENT_SPLIT.split(text) if len(s.strip()) > 25]


def _find(text: str, sentences: list[str], patterns: list[str]) -> tuple[str, str | None]:
    """Retourne (statut, citation). ok si >= 2 marqueurs distincts, partiel si 1."""
    hits: list[str] = []
    for pattern in patterns:
        if re.search(pattern, text, re.I):
            hits.append(pattern)
    if not hits:
        return "missing", None
    quote = None
    for sentence in sentences:
        if any(re.search(p, sentence, re.I) for p in hits):
            quote = sentence[:240]
            break
    return ("ok" if len(hits) >= 2 else "partial"), quote


def simulate(text: str, title: str | None = None) -> dict[str, Any]:
    text = (text or "").strip()
    sentences = _sentences(text)
    words = len(re.findall(r"[\wÀ-ÿ'-]+", text))
    items: list[dict[str, Any]] = []
    score = 0.0
    weights = {"ok": 2, "partial": 1, "missing": 0}

    for crit in CRITERIA:
        status, quote = _find(text, sentences, crit["markers"])
        score += weights[status]
        items.append({
            "name": crit["name"],
            "status": status,
            "score": weights[status],
            "max": 2,
            "quote": quote,
            "advice": crit["advice"] if status != "ok" else None,
        })

    total = len(CRITERIA) * 2
    pct = round(100 * score / total)
    missing = [i["name"] for i in items if i["status"] == "missing"]
    partial = [i["name"] for i in items if i["status"] == "partial"]

    if pct >= 80:
        recommendation = "Révisions mineures"
    elif pct >= 55:
        recommendation = "Révisions majeures"
    else:
        recommendation = "Rejet en l'état — éléments méthodologiques insuffisants"

    tables = [{
        "heading": "Grille d'évaluation",
        "columns": ["Critère", "Statut", "Score", "Justification (citation du manuscrit)"],
        "rows": [
            [i["name"], {"ok": "présent", "partial": "partiel", "missing": "absent"}[i["status"]],
             f"{i['score']}/{i['max']}", (i["quote"] or "—")[:150]]
            for i in items
        ],
    }]

    sections = [
        {
            "heading": "Recommandation",
            "paragraphs": [
                f"Score de recevabilité : {score:.0f}/{total} ({pct} %). Verdict : {recommendation}.",
                f"Manuscrit analysé : {words} mots, {len(sentences)} phrases." if words else "Texte vide.",
            ],
        },
        {
            "heading": "Points à corriger en priorité",
            "bullets": ([f"{name} — absent" for name in missing]
                        + [f"{name} — partiel" for name in partial]) or
                       ["Aucun critère manquant : le manuscrit couvre les neuf points de la grille."],
        },
        {
            "heading": "Détail des critères",
            "evidence": [
                {"text": f"{i['name']} ({i['score']}/2) — {i['quote']}", "cites": []}
                for i in items if i["quote"]
            ],
        },
    ]

    if missing:
        sections.append({
            "heading": "Ce qu'un relecteur demanderait",
            "bullets": [next(c["advice"] for c in CRITERIA if c["name"] == name) for name in missing],
        })

    return {
        "title": title or "Évaluation par les pairs simulée",
        "lead": ("Grille déterministe en neuf points : chaque critère est justifié par une phrase du "
                 "manuscrit, sans jugement de valeur sur le fond scientifique."),
        "sections": sections,
        "extras": {
            "kind": "rubric",
            "score": pct,
            "raw_score": score,
            "total": total,
            "recommendation": recommendation,
            "counts": dict(Counter(i["status"] for i in items)),
            "items": items,
            "tables": tables,
        },
    }
