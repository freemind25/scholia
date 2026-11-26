"""Petits outils textuels déterministes (aucun appel à un LLM externe).

Ils sont volontairement explicables : chaque sortie peut être justifiée par une
règle ou une statistique sur le texte fourni.
"""
from __future__ import annotations

import math
import re
import statistics
from collections import Counter
from typing import Any

STOP_FR = set("""le la les de des du un une et ou mais donc or ni car que qui quoi dont ou à au aux en dans par pour sur sous avec sans
chez vers entre est sont était étaient être avoir a ont avait avaient ce cet cette ces cela ceux celle celles il elle ils elles nous vous
leur leurs se sa son ses mon ma mes ton ta tes notre nos votre vos plus moins très aussi bien tout tous toute toutes même autres autre
comme si alors ainsi donc puis ensuite enfin déjà encore ne pas que quand lorsque depuis pendant avant après""".split())

CLICHES = [
    "il est important de noter", "il convient de souligner", "en outre", "de plus,", "par ailleurs,",
    "en conclusion", "en définitive", "il est essentiel", "dans le paysage actuel", "à l'ère de",
    "dans un monde où", "il est crucial", "force est de constater", "notamment", "en effet,",
    "cette approche permet", "en résumé", "pour conclure", "de manière significative",
    "crucial", "essentiel", "primordial", "incontournable", "riche", "vaste", "pléthore",
]

REPLACEMENTS: list[tuple[str, str, str]] = [
    (r"\bil est important de noter que\b", "", "formule creuse"),
    (r"\bil convient de souligner que\b", "", "formule creuse"),
    (r"\bdans le but de\b", "pour", "lourdeur"),
    (r"\bafin de\b", "pour", "lourdeur"),
    (r"\bpar ailleurs\b", "et", "connecteur automatique"),
    (r"\ben outre\b", "et", "connecteur automatique"),
    (r"\bde plus,\s*", "Et ", "connecteur automatique"),
    (r"\bnotamment\b", "en particulier", "tique de rédaction IA"),
    (r"\bdans le cadre de\b", "pour", "lourdeur"),
    (r"\bun certain nombre de\b", "plusieurs", "périphrase"),
    (r"\bprocéder à\b", "faire", "lourdeur"),
    (r"\bde manière significative\b", "nettement", "adverbe générique"),
    (r"\bdu fait que\b", "parce que", "lourdeur"),
    (r"\bà l'heure actuelle\b", "aujourd'hui", "cliché"),
]


def sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text.strip())
    parts = re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý0-9(\"'])", text)
    return [p.strip() for p in parts if p.strip()]


def words(text: str) -> list[str]:
    return re.findall(r"[A-Za-zÀ-ÿ']{2,}", text.lower())


def _tf_scores(text: str) -> dict[str, float]:
    toks = [w for w in words(text) if w not in STOP_FR and len(w) > 3]
    counts = Counter(toks)
    if not counts:
        return {}
    top = counts.most_common(40)
    max_c = top[0][1]
    return {w: c / max_c for w, c in top}


def _sentence_score(sent: str, tf: dict[str, float], position: int, total: int) -> float:
    toks = [w for w in words(sent) if w not in STOP_FR]
    if not toks:
        return 0.0
    density = sum(tf.get(w, 0) for w in toks) / (len(toks) ** 0.5)
    pos_bonus = 1.25 if position == 0 else (1.1 if position < 3 else 1.0)
    end_bonus = 1.05 if position == total - 1 else 1.0
    length_fit = 1.0 - min(0.35, abs(len(sent) - 160) / 700)
    return density * pos_bonus * end_bonus * length_fit


def summarize(text: str, mode: str = "summary") -> dict[str, Any]:
    sents = sentences(text)
    if not sents:
        return {"error": "texte vide"}
    tf = _tf_scores(text)
    scored = [
        (i, s, _sentence_score(s, tf, i, len(sents))) for i, s in enumerate(sents)
    ]
    k = max(2, min(len(sents), round(len(sents) * 0.28) or 3))
    keep = sorted(sorted(scored, key=lambda x: x[2], reverse=True)[:k], key=lambda x: x[0])
    original_words = len(words(text))
    summary_words = sum(len(words(s)) for _, s, _ in keep)

    key_terms = [w for w, _ in Counter(
        w for w in words(text) if w not in STOP_FR and len(w) > 4
    ).most_common(8)]

    return {
        "mode": mode,
        "stats": {
            "sentences": len(sents),
            "words": original_words,
            "summary_words": summary_words,
            "compression": f"{round(100 - 100 * summary_words / max(1, original_words))} %",
        },
        "key_terms": key_terms,
        "paragraph": " ".join(s for _, s, _ in keep),
        "bullets": [{"text": s, "position": i + 1, "score": round(sc, 3)} for i, s, sc in keep],
        "method": "Sélection extractive : phrases classées par densité de termes saillants (TF), position et longueur. Aucune reformulation.",
    }


def humanize(text: str) -> dict[str, Any]:
    changes: list[dict[str, str]] = []
    out = text
    for pattern, replacement, reason in REPLACEMENTS:
        def _sub(m: re.Match) -> str:
            changes.append({"before": m.group(0).strip(), "after": replacement.strip(), "reason": reason})
            return replacement
        out = re.sub(pattern, _sub, out, flags=re.I)

    # découpe des phrases trop longues
    rebuilt = []
    for sent in sentences(out):
        n = len(words(sent))
        if n > 34:
            pieces = re.split(r"(?<=[;:])\s+|\s+(?=ce qui\s)|\s+(?=et qui\s)", sent)
            if len(pieces) > 1:
                rebuilt.append(". ".join(p.strip(" ;:,").capitalize() for p in pieces if p.strip()))
                changes.append({"before": f"phrase de {n} mots", "after": "phrase scindée", "reason": "longueur excessive"})
                continue
        rebuilt.append(sent)
    out = " ".join(rebuilt)

    # répétitions de connecteurs en tête de phrase
    starts = Counter(s.split()[0].lower() for s in sentences(out) if s.split())
    repeated = [w for w, c in starts.items() if c >= 3 and w in {"et", "mais", "ainsi", "donc", "aussi", "cependant"}]
    for w in repeated:
        changes.append({"before": f"« {w} » en tête de {starts[w]} phrases", "after": "varié", "reason": "répétition de connecteur"})

    return {
        "text": out,
        "changes": changes[:40],
        "n_changes": len(changes),
        "stats": {
            "words": len(words(out)),
            "sentences": len(sentences(out)),
            "avg_sentence": round(len(words(out)) / max(1, len(sentences(out))), 1),
        },
        "method": "Réécriture par règles : suppression des formules creuses, simplification des périphrases, éclatement des phrases > 34 mots. Le sens et les chiffres ne sont pas modifiés.",
    }


def detect(text: str) -> dict[str, Any]:
    sents = sentences(text)
    if len(sents) < 3:
        return {"error": "fournir au moins trois phrases"}
    lens = [len(words(s)) for s in sents]
    avg = statistics.mean(lens)
    burstiness = statistics.pstdev(lens) / avg if avg else 0
    lex = len({w for w in words(text)}) / max(1, len(words(text)))
    low = text.lower()
    hits = [c for c in CLICHES if c in low]
    dash_density = (text.count("—") + text.count("–")) / max(1, len(sents))
    bullet_density = len(re.findall(r"^\s*[-*•\d]+[.)]?\s", text, re.M)) / max(1, len(sents))

    signals = []
    score = 40.0
    if burstiness < 0.32:
        score += 18
        signals.append(("régularité", f"Écart-type des longueurs de phrase très faible ({burstiness:.2f}) — signature d'un texte généré."))
    else:
        score -= 10
        signals.append(("variation", f"Longueurs de phrase irrégulières ({burstiness:.2f}) — plutôt humain."))
    if len(hits) >= 4:
        score += 14
        signals.append(("clichés", f"{len(hits)} formules génériques détectées : {', '.join(hits[:5])}."))
    if lex < 0.42:
        score += 8
        signals.append(("lexique", f"Diversité lexicale faible ({lex:.2f})."))
    if dash_density > 0.35:
        score += 6
        signals.append(("ponctuation", "Usage intensif du tiret cadratin."))
    if bullet_density > 0.6:
        score += 5
        signals.append(("structure", "Structure très régulière en listes."))
    score = max(3, min(97, round(score)))

    per_sentence = []
    for s in sents:
        s_len = len(words(s))
        suspect = 0
        if abs(s_len - avg) < 2.5 and avg > 18:
            suspect += 2
        if any(c in s.lower() for c in CLICHES):
            suspect += 2
        if "—" in s:
            suspect += 1
        if suspect >= 2:
            per_sentence.append({"text": s[:240], "flag": suspect})

    return {
        "score": score,
        "label": "Signaux forts de génération" if score >= 70 else ("Signaux modérés" if score >= 45 else "Peu de signaux de génération"),
        "signals": [{"name": n, "detail": d} for n, d in signals],
        "metrics": {
            "sentences": len(sents),
            "words": len(words(text)),
            "avg_sentence": round(avg, 1),
            "burstiness": round(burstiness, 3),
            "lexical_diversity": round(lex, 3),
            "cliche_hits": len(hits),
        },
        "flagged": per_sentence[:6],
        "method": "Heuristiques de surface (régularité, clichés, diversité lexicale, ponctuation). Ce n'est pas un détecteur entraîné : ne l'utilisez pas comme preuve.",
    }


def outline(text: str) -> dict[str, Any]:
    sents = sentences(text)
    if not sents:
        return {"error": "texte vide"}
    tf = _tf_scores(text)
    candidates = [
        w for w, _ in Counter(
            w for w in words(text) if w not in STOP_FR and len(w) > 5
        ).most_common(6)
    ]
    sections = []
    for term in candidates[:5]:
        related = [s for s in sents if term in s.lower()][:3]
        if not related:
            continue
        sections.append({
            "heading": term.capitalize(),
            "bullets": related,
            "weight": round(tf.get(term, 0), 2),
        })
    return {
        "sections": sections,
        "method": "Plan dérivé des termes les plus fréquents du texte et des phrases où ils apparaissent.",
    }
