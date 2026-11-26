"""Polissage de manuscrit : passe déterministe de lisibilité (aucun LLM).

Trois familles de corrections : formules creuses supprimées, phrases trop longues
scindées, typographie normalisée. Chaque modification est tracée avec sa règle,
pour que l'auteur puisse accepter ou refuser ligne par ligne.
"""
from __future__ import annotations

import re
from typing import Any

FILLERS = [
    (r"\bil est important de (noter|souligner) que\b", ""),
    (r"\bil convient de (noter|souligner) que\b", ""),
    (r"\bforce est de constater que\b", ""),
    (r"\bdans le cadre de\b", "dans"),
    (r"\bau niveau de\b", "à"),
    (r"\bafin de\b", "pour"),
    (r"\bde manière significative\b", "significativement"),
    (r"\bun certain nombre de\b", "plusieurs"),
    (r"\ben ce qui concerne\b", "pour"),
    (r"\bdu fait (que|de)\b", "parce que"),
    (r"\bit is important to note that\b", ""),
    (r"\bin order to\b", "to"),
    (r"\bdue to the fact that\b", "because"),
    (r"\ba large number of\b", "many"),
    (r"\bin the context of\b", "in"),
    (r"\bit should be noted that\b", ""),
    (r"\bat the present time\b", "now"),
]

TYPO = [
    (r"[ \t]{2,}", " "),
    (r"\s+([,.;:])", r"\1"),
    (r"\b(\w+) \1\b", r"\1"),
    (r"\.\.+", "."),
    (r"\s+\.", "."),
]

CONNECTORS = r"(, (?:et|ou|mais|car|donc)\s|; )"


def _sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def polish(text: str) -> dict[str, Any]:
    original = text or ""
    changes: list[dict[str, str]] = []
    working = original

    for pattern, replacement in FILLERS:
        for match in re.finditer(pattern, working, re.I):
            changes.append({"rule": "Formule creuse", "before": match.group(0),
                            "after": replacement or "(supprimé)"})
        working = re.sub(pattern, replacement, working, flags=re.I)

    for pattern, replacement in TYPO:
        for match in re.finditer(pattern, working):
            if match.group(0).strip() and match.group(0) != replacement:
                changes.append({"rule": "Typographie", "before": match.group(0), "after": replacement})
        working = re.sub(pattern, replacement, working)

    # scission des phrases trop longues (plus de 32 mots)
    rebuilt: list[str] = []
    for sentence in _sentences(working):
        words = sentence.split()
        if len(words) > 32:
            parts = re.split(CONNECTORS, sentence, maxsplit=1)
            if len(parts) >= 3:
                head = parts[0].rstrip(" ,;")
                tail = (parts[1] + parts[2]).strip(" ,;")
                tail = re.sub(r"^(et|ou|mais|car|donc)\s+", "", tail, flags=re.I)
                if tail:
                    tail = tail[0].upper() + tail[1:]
                rebuilt.append(head.rstrip(".") + ".")
                rebuilt.append(tail.rstrip() + ("" if tail.endswith((".", "!", "?")) else "."))
                changes.append({"rule": "Phrase longue scindée", "before": sentence[:90] + "…",
                                "after": (head[:60] + " […] " + tail[:60])})
                continue
        rebuilt.append(sentence)
    working = " ".join(rebuilt)
    working = re.sub(r"\s{2,}", " ", working).strip()
    working = re.sub(r"(^|\. )([a-zà-ÿ])", lambda m: m.group(1) + m.group(2).upper(), working)

    before_sentences = _sentences(original)
    after_sentences = _sentences(working)
    metrics = {
        "mots": [len(original.split()), len(working.split())],
        "phrases": [len(before_sentences), len(after_sentences)],
        "longueur moyenne": [
            round(len(original.split()) / max(1, len(before_sentences)), 1),
            round(len(working.split()) / max(1, len(after_sentences)), 1),
        ],
        "modifications": len(changes),
    }

    tables = [{
        "heading": "Journal des modifications",
        "columns": ["Règle", "Avant", "Après"],
        "rows": [[c["rule"], c["before"][:70], c["after"][:70]] for c in changes[:25]] or [["—", "aucune", "—"]],
    }]

    return {
        "title": "Polissage de manuscrit",
        "lead": (f"{len(changes)} modification(s) proposée(s), toutes réversibles : le texte d'origine "
                 "reste disponible, chaque changement est listé avec sa règle."),
        "sections": [
            {"heading": "Texte poli", "paragraphs": [working or "(texte vide)"]},
            {"heading": "Indicateurs de lisibilité", "bullets": [
                f"Mots : {metrics['mots'][0]} → {metrics['mots'][1]}",
                f"Phrases : {metrics['phrases'][0]} → {metrics['phrases'][1]}",
                f"Longueur moyenne : {metrics['longueur moyenne'][0]} → {metrics['longueur moyenne'][1]} mots",
                f"Corrections appliquées : {metrics['modifications']}",
            ]},
        ],
        "extras": {
            "kind": "diff",
            "changes": changes[:40],
            "metrics": metrics,
            "text": working,
            "tables": tables,
        },
        "references": [],
    }
