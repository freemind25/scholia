"""Moteur de synthèse extractive et sourcée.

Principe : aucun contenu n'est inventé. Le texte produit est soit
  * une phrase de cadrage calculée à partir de statistiques réelles du corpus,
  * soit un extrait verbatim d'un abstract, toujours annoté de ses sources.

Les étapes : extraction de mots-clés -> regroupement thématique du corpus ->
sélection de phrases représentatives (méthodes, résultats, lacunes) -> plan.
"""
from __future__ import annotations

import math
import re
import statistics
from collections import Counter
from typing import Any, Iterable

from . import synth

STOP = set(
    """
a an the and or of to in for on with by from as at is are was were be been being this that these those
we our you your it its they their he she his her not no nor but if then than so such can could may might
will would should do does did done have has had also more most other others into within during between
using used use based upon via toward towards however therefore thus here there which who whom whose what
when where why how all any both each few many some own same too very s t just don now new two one three
le la les de des du un une et ou pour par dans sur avec sans sous entre chez est sont ete etee cette ces
ce cet il elle ils elles nous vous leur leurs qui que quoi dont ou lors ainsi mais donc car alors afin
plus moins tres aussi autre autres etre avoir fait faire selon cela ceux celle celles son sa ses notre
nos votre vos aux au d l j c n y
after before however moreover furthermore therefore information study studies paper article review research
analysis analyses data result results effect effects evidence approach approaches method methods finding findings
present presents presented show shows showed shown paper's aim aims objective objectives conclusion conclusions
introduction background discussion limitations large high low first second third last recent currently well may
might must shall across per among along whether while although though since despite toward towards
""".split()
)

CUE = {
    "methods": re.compile(
        r"\b(we (propose|present|introduce|develop|design|describe|report)|our (method|approach|framework|model|architecture|system|protocol|dataset)|"
        r"method(s|ology)?|approach|framework|architecture|pipeline|dataset|benchmark|experiment(s|al)?|training|algorithm|protocol|survey|cohort|randomi[sz]ed)\b",
        re.I,
    ),
    "results": re.compile(
        r"(\d+(?:\.\d+)?\s?%|outperform|improv\w*|achiev\w*|results? (show|indicate|suggest|reveal)|we (find|found|observe|show)|"
        r"significant\w*|increase[sd]?|reduc\w*|higher|lower|state[- ]of[- ]the[- ]art|sota|robust\w*|effective\w*)",
        re.I,
    ),
    "gaps": re.compile(
        r"(however|limitation\w*|future work|remains? (unclear|open|unknown|challenging)|further (research|study|work)|"
        r"not (yet )?(addressed|explored|clear)|open (question|problem)|we (do not|did not|cannot)|"
        r"under[- ]explored|little is known|scarce|need for)",
        re.I,
    ),
    "framing": re.compile(
        r"\b(important|critical|crucial|key|essential|challenge|problem|promising|recent|rapid|growing|widely|fundamental)\b",
        re.I,
    ),
}


# --------------------------------------------------------------------------- #
# phrases-clés
# --------------------------------------------------------------------------- #
def _tokens(text: str) -> list[str]:
    return re.findall(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ\-']+", (text or "").lower())


def _keyphrases(texts: Iterable[str], top: int = 14) -> list[tuple[str, int]]:
    counts: Counter[str] = Counter()
    for text in texts:
        toks = [t for t in _tokens(text)]
        for n in (3, 2, 1):
            for i in range(len(toks) - n + 1):
                gram = toks[i : i + n]
                if gram[0] in STOP or gram[-1] in STOP:
                    continue
                if any(len(w) < 4 or w in STOP for w in gram):
                    continue
                counts[" ".join(gram)] += 1

    scored = {
        p: c * (1.0 + 0.55 * (p.count(" ") + 1)) for p, c in counts.items() if c >= 2
    }
    ordered = sorted(scored.items(), key=lambda kv: kv[1], reverse=True)

    kept: list[tuple[str, int]] = []
    for phrase, score in ordered:
        if any(phrase in k and score <= s * 1.25 for k, s in kept):
            continue
        if any(k in phrase and s >= score for k, s in kept):
            continue
        kept.append((phrase, score))
        if len(kept) >= top:
            break
    return kept


def _contains(haystack: str, phrase: str) -> bool:
    return bool(re.search(r"\b" + re.escape(phrase) + r"\b", haystack))


# --------------------------------------------------------------------------- #
# phrases d'abstract
# --------------------------------------------------------------------------- #
BAD = re.compile(r"(©|copyright|all rights reserved|licen[cs]e|doi:|https?://|figure \d|table \d|et al\.)", re.I)


def _sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text or "")
    raw = re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-Ý(\"'])", text)
    out = []
    for s in raw:
        s = s.strip()
        if not (70 <= len(s) <= 460):
            continue
        if BAD.search(s):
            continue
        if s.count(",") > 8 and len(s) > 380:
            continue
        out.append(s)
    return out


def _jaccard(a: str, b: str) -> float:
    ta = {t for t in _tokens(a) if t not in STOP and len(t) > 3}
    tb = {t for t in _tokens(b) if t not in STOP and len(t) > 3}
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _pick_evidence(
    papers: list[dict[str, Any]],
    *,
    k: int,
    used: set[str],
    cue: str | None = None,
    theme_terms: list[str] | None = None,
    prefer_first: bool = False,
) -> list[dict[str, Any]]:
    """Sélectionne jusqu'à k phrases, d'articles distincts, jamais réutilisées."""
    candidates: list[tuple[float, str, dict[str, Any]]] = []
    for paper in papers:
        sentences = _sentences(paper.get("abstract") or "")
        for idx, sent in enumerate(sentences):
            key = sent[:90].lower()
            if key in used:
                continue
            score = 0.0
            if cue and CUE[cue].search(sent):
                score += 3.0
            if theme_terms:
                score += 0.9 * sum(1 for t in theme_terms if _contains(sent.lower(), t))
            if re.search(r"\d", sent):
                score += 0.5
            if prefer_first:
                score += max(0.0, 1.5 - 0.5 * idx)
            if 120 <= len(sent) <= 320:
                score += 0.6
            if CUE["framing"].search(sent):
                score += 0.3
            score += 0.25 * min(3, paper.get("citations", 0) ** 0.5)
            candidates.append((score, sent, paper))

    candidates.sort(key=lambda c: c[0], reverse=True)
    chosen: list[dict[str, Any]] = []
    seen_papers: set[int] = set()
    for score, sent, paper in candidates:
        if id(paper) in seen_papers:
            continue
        if any(_jaccard(sent, c["text"]) > 0.45 for c in chosen):
            continue
        used.add(sent[:90].lower())
        seen_papers.add(id(paper))
        chosen.append({"text": sent, "cites": [paper["n"]], "lang": "en", "db": paper.get("source_db")})
        if len(chosen) >= k:
            break
    if len(chosen) < k:
        # deuxième passe : autoriser plusieurs phrases du même article
        for score, sent, paper in candidates:
            if any(c["text"] == sent for c in chosen):
                continue
            if any(_jaccard(sent, c["text"]) > 0.45 for c in chosen):
                continue
            used.add(sent[:90].lower())
            chosen.append({"text": sent, "cites": [paper["n"]], "lang": "en", "db": paper.get("source_db")})
            if len(chosen) >= k:
                break
    return chosen


# --------------------------------------------------------------------------- #
# clustering TF-IDF déterministe
# --------------------------------------------------------------------------- #
def _cos(a: dict[str, float], b: dict[str, float]) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(v * b.get(t, 0.0) for t, v in a.items())


def _tfidf(usable: list[dict[str, Any]]) -> tuple[list[dict[str, float]], Counter[str]]:
    docs: list[list[str]] = []
    df: Counter[str] = Counter()
    for r in usable:
        toks = [t for t in _tokens(r["title"]) if t not in STOP and len(t) > 3] * 3
        toks += [t for t in _tokens((r.get("abstract") or "")[:1400]) if t not in STOP and len(t) > 3]
        docs.append(toks)
        df.update(set(toks))
    n = max(1, len(docs))
    vecs = []
    for toks in docs:
        tf = Counter(toks)
        v = {t: (1 + math.log(c)) * math.log(1 + n / df[t]) for t, c in tf.items() if df[t] > 1 and len(t) > 3}
        norm = math.sqrt(sum(x * x for x in v.values())) or 1.0
        vecs.append({t: x / norm for t, x in v.items()})
    return vecs, df


def _too_close(phrase: str, taken: set[str]) -> bool:
    """Deux étiquettes ne doivent pas désigner le même axe."""
    pt = {w for w in phrase.split() if w not in STOP}
    for other in taken:
        ot = {w for w in other.split() if w not in STOP}
        if not pt or not ot:
            continue
        if pt <= ot or ot <= pt:
            return True
        shared = pt & ot
        if shared and (len(pt) <= 2 or len(ot) <= 2 or len(shared) >= 2 or min(len(pt), len(ot)) >= 3):
            return True
        if len(shared) / len(pt | ot) >= 0.6:
            return True
    return False


GENERIC = {
    "effective", "potential", "environmental", "systematic", "important", "significant", "different",
    "various", "possible", "current", "novel", "recent", "results", "findings", "overall", "general",
    "specific", "particular", "multiple", "several", "further", "future", "better", "higher", "lower",
    "improved", "increased", "reduced", "positive", "negative", "strong", "weak", "large", "small",
    "sources", "impacts", "effects", "health", "risk", "risks", "review", "overview", "insights",
    "related", "provides", "provide", "shows", "show", "using", "based", "studies", "study",
    "article", "articles", "paper", "papers", "approach", "approaches", "including", "respect",
    "knowledge", "understanding", "evidence", "literature", "article", "articles", "role",
    # termes académiques génériques : mauvais libellés d'axe quand ils passent seuls
    "accurate", "accuracy", "experiment", "experiments", "experimental", "contact", "contacts",
    "computational", "computation", "evaluation", "evaluations", "evaluate", "comparison",
    "performance", "dataset", "datasets", "technique", "techniques", "method", "methods",
    "model", "models", "work", "works", "benchmark", "benchmarks", "analysis", "analyses",
    "assessment", "measure", "measures", "measurement", "measurements", "parameter", "parameters",
    "condition", "conditions", "process", "processes", "system", "systems", "methodology",
    "framework", "frameworks", "task", "tasks", "setting", "settings", "context",
    "activity", "activities", "dependencies", "dependency", "influence", "differences",
    "prediction", "predictions", "improving", "promote", "promotes", "promoted", "existing",
    "recently", "integrating", "integrated", "address", "addresses", "associated", "associate",
    "proposed", "conducted", "reported", "observed", "suggest", "suggests", "suggested",
    "predicting", "predicted", "target", "targets", "factor", "factors", "architecture",
    "architectures", "learning", "neural", "series", "feature", "features", "value", "values",
    "environment", "environments", "temporal", "temporal",
}


def _label_cluster(
    members: list[int],
    usable: list[dict[str, Any]],
    all_phrases: list[tuple[str, int]],
    taken: set[str],
    centroid_terms: list[str] | None = None,
) -> tuple[str, list[str]]:
    texts = {i: (usable[i]["title"] + ". " + (usable[i].get("abstract") or "")).lower() for i in members}

    def ranked(pool: list[tuple[str, int]], min_share: float) -> list[str]:
        scored: list[tuple[float, str]] = []
        for phrase, freq in pool:
            if phrase.startswith("-") or phrase.endswith("-") or phrase.count("-") > 1:
                continue  # fragment de mot composé (« non-rapid » / « time-series »)
            inside = sum(1 for i in members if _contains(texts[i], phrase))
            if inside < max(2, len(members) * min_share):
                continue
            purity = inside / max(1, len(members))
            exclusivity = len(members) / max(1, freq)
            scored.append((purity * (1 + 0.35 * phrase.count(" ")) * exclusivity, phrase))
        scored.sort(reverse=True)
        return [p for _s, p in scored]

    multi = [kv for kv in all_phrases if kv[0].count(" ") == 1]
    single = [
        kv
        for kv in all_phrases
        if kv[0].count(" ") == 0 and len(kv[0]) >= 6 and kv[1] >= 3
        and kv[0] not in GENERIC and "-" not in kv[0]
    ]

    best = None
    for pool, share in ((multi, 0.2), (single, 0.55)):
        for phrase in ranked(pool, share):
            if not _too_close(phrase, taken):
                best = phrase
                break
        if best:
            break
    if best is None and centroid_terms:
        options = [
            t for t in centroid_terms
            if t not in STOP and t not in GENERIC and len(t) > 4 and not _too_close(t, taken)
        ]
        if options:
            best = " & ".join(options[:2])
    if best is None:
        corpus = " ".join(usable[i]["title"] for i in members)
        options = [t for t, _ in _keyphrases([corpus], top=6) if t not in STOP and not _too_close(t, taken)]
        best = options[0] if options else f"axe {len(taken) + 1}"

    keywords: list[str] = []
    scored_kw: list[tuple[float, str]] = []
    for phrase, freq in all_phrases:
        if phrase == best or phrase in taken or _too_close(phrase, {best}):
            continue
        if phrase.count(" ") == 0 and (phrase in GENERIC or len(phrase) < 7):
            continue
        inside = sum(1 for i in members if _contains(texts[i], phrase))
        if inside < max(2, len(members) * 0.3):
            continue
        purity = inside / max(1, len(members))
        exclusivity = len(members) / max(1, freq)
        bonus = 1.15 if phrase.count(" ") == 1 else 1.0
        scored_kw.append((purity * exclusivity * bonus, phrase))
    scored_kw.sort(reverse=True)
    # priorité aux locutions (deux mots) : plus informatives qu'un mot isolé
    for want_multi in (True, False):
        for _s, phrase in scored_kw:
            if (phrase.count(" ") == 1) != want_multi:
                continue
            if want_multi is False and len(keywords) >= 2:
                break
            if any(_too_close(phrase, {k.lower()}) for k in keywords):
                continue
            keywords.append(_theme_label(phrase))
            if len(keywords) == 3:
                break
        if len(keywords) >= 3:
            break
    return best, keywords


def _cluster_corpus(usable: list[dict[str, Any]]) -> list[dict[str, Any]]:
    n = len(usable)
    if n < 4:
        return [{
            "phrase": "corpus restreint",
            "label": "Vue d'ensemble",
            "members": list(range(n)),
            "keywords": [],
        }]
    vecs, _df = _tfidf(usable)
    k = max(2, min(4, round((n / 4) ** 0.5)))
    order = sorted(range(n), key=lambda i: usable[i]["score"], reverse=True)
    seeds = [order[0]]
    while len(seeds) < k:
        far = max(
            (i for i in range(n) if i not in seeds),
            key=lambda i: min(1 - _cos(vecs[i], vecs[s]) for s in seeds),
        )
        seeds.append(far)
    cent = [dict(vecs[s]) for s in seeds]
    assign = [-1] * n
    for _ in range(15):
        changed = False
        for i, v in enumerate(vecs):
            sims = [_cos(v, c) for c in cent]
            best = max(range(k), key=lambda j: sims[j])
            if best != assign[i]:
                assign[i] = best
                changed = True
        for ci in range(k):
            parts = [vecs[i] for i in range(n) if assign[i] == ci]
            if not parts:
                far = max(range(n), key=lambda i: min(1 - _cos(vecs[i], c) for c in cent))
                cent[ci] = dict(vecs[far])
                assign[far] = ci
                continue
            acc: Counter[str] = Counter()
            for m in parts:
                for t, x in m.items():
                    acc[t] += x
            norm = math.sqrt(sum(x * x for x in acc.values())) or 1.0
            cent[ci] = {t: x / norm for t, x in acc.items()}
        if not changed:
            break

    used = sorted({a for a in assign if a >= 0})
    remap = {c: i for i, c in enumerate(used)}
    assign = [remap.get(a, 0) for a in assign]
    groups: list[list[int]] = [[] for _ in used]
    for i, a in enumerate(assign):
        groups[a].append(i)
    conf = list(groups)

    title_phrases = _keyphrases([r["title"] for r in usable], top=30)
    abstract_phrases = _keyphrases(
        [(r.get("abstract") or "")[:900] for r in usable], top=50
    )
    seen: set[str] = set()
    all_phrases: list[tuple[str, int]] = []
    full_texts = [(r["title"] + " " + (r.get("abstract") or "")).lower() for r in usable]
    for pool in (title_phrases, abstract_phrases):
        for phrase, freq in pool:
            if phrase in seen:
                continue
            seen.add(phrase)
            # une expression présente dans presque tout le corpus ne distingue rien
            if sum(1 for t in full_texts if _contains(t, phrase)) > 0.45 * len(usable):
                continue
            all_phrases.append((phrase, freq))

    taken: set[str] = set()
    themes = []
    for members in sorted(groups, key=len, reverse=True):
        if not members:
            continue
        ci = next((j for j in range(len(cent)) if conf[j] == members), None)
        centroid_terms: list[str] = []
        if ci is not None:
            centroid_terms = [t for t, _w in sorted(cent[ci].items(), key=lambda kv: kv[1], reverse=True)[:14]]
        phrase, keywords = _label_cluster(members, usable, all_phrases, taken, centroid_terms)
        taken.add(phrase)
        themes.append({
            "phrase": phrase,
            "label": _theme_label(phrase),
            "members": sorted(members),
            "keywords": keywords,
        })
    return themes


# --------------------------------------------------------------------------- #
# construction de la revue
# --------------------------------------------------------------------------- #
def _theme_label(phrase: str) -> str:
    words = phrase.split()
    out = []
    for i, w in enumerate(words):
        out.append(w.capitalize() if i == 0 or w not in STOP else w)
    label = " ".join(out)
    return label[0].upper() + label[1:]


def build_review(query: str, records: list[dict[str, Any]]) -> dict[str, Any]:
    # 1. corpus exploitable -------------------------------------------------- #
    usable = [r for r in records if len(r.get("abstract") or "") >= 220][:36]
    if len(usable) < 3:
        usable = [r for r in records if r.get("abstract")][:36]
    for i, r in enumerate(usable, 1):
        r["n"] = i

    years = [r["year"] for r in usable if r.get("year")]
    dbs = Counter()
    for r in usable:
        for db in (r.get("source_db") or "").split(" + "):
            dbs[db] += 1
    total_cit = sum(r.get("citations", 0) for r in usable)

    # 2. thèmes -------------------------------------------------------------- #
    themes = _cluster_corpus(usable)

    theme_meta = []
    for t in themes:
        papers = [usable[i] for i in t["members"]]
        tyears = [p["year"] for p in papers if p.get("year")]
        theme_meta.append(
            {
                "label": t["label"],
                "phrase": t["phrase"],
                "size": len(papers),
                "mean_citations": round(statistics.mean([p.get("citations", 0) for p in papers]), 1),
                "year_min": min(tyears) if tyears else None,
                "year_max": max(tyears) if tyears else None,
                "keywords": t["keywords"],
                "paper_ids": [p["n"] for p in papers],
            }
        )

    # 3. sections ------------------------------------------------------------ #
    used: set[str] = set()
    sections: list[dict[str, Any]] = []

    span = f"{min(years)}–{max(years)}" if years else "période non précisée"
    axes_txt = f"{len(theme_meta)} axe" if len(theme_meta) == 1 else f"{len(theme_meta)} axes"
    intro_lead = (
        f"Le corpus retenu compte {len(usable)} travaux couvrant {span}, structuré en {axes_txt} de littérature. "
        f"Le texte ci-dessous est rédigé ; les extraits verbatim qui l'appuient sont fournis à la suite."
    )
    sections.append(
        {
            "id": "cadrage",
            "kind": "intro",
            "heading": "Cadrage du corpus",
            "lead": intro_lead,
            "evidence": _pick_evidence(
                sorted(usable, key=lambda r: r["score"], reverse=True)[:8],
                k=3,
                used=used,
                cue="framing",
                prefer_first=True,
            ),
        }
    )

    for t_meta, t in zip(theme_meta, themes):
        papers = sorted((usable[i] for i in t["members"]), key=lambda r: r["score"], reverse=True)
        lead = (
            f"{t_meta['label']} — {t_meta['size']} article(s)"
            + (f", {t_meta['year_min']}–{t_meta['year_max']}" if t_meta["year_min"] else "")
            + f", {t_meta['mean_citations']} citations en moyenne par article."
        )
        sections.append(
            {
                "id": f"theme-{len(sections)}",
                "kind": "theme",
                "heading": t_meta["label"],
                "lead": lead,
                "evidence": _pick_evidence(
                    papers, k=4, used=used, theme_terms=[t["phrase"]] + [k.lower() for k in t_meta["keywords"][:2]]
                ),
            }
        )

    sections.append(
        {
            "id": "methodes",
            "kind": "methods",
            "heading": "Méthodes et protocoles comparés",
            "lead": "Convergence des protocoles observés dans les abstracts (extraits originaux en anglais).",
            "evidence": _pick_evidence(sorted(usable, key=lambda r: r["score"], reverse=True), k=4, used=used, cue="methods"),
        }
    )
    sections.append(
        {
            "id": "resultats",
            "kind": "results",
            "heading": "Résultats et force des preuves",
            "lead": "Énoncés de résultats, avec la mention chiffrée telle qu'elle apparaît dans la source.",
            "evidence": _pick_evidence(sorted(usable, key=lambda r: r["score"], reverse=True), k=4, used=used, cue="results"),
        }
    )
    gaps_evidence = _pick_evidence(
        sorted(usable, key=lambda r: r["score"], reverse=True), k=4, used=used, cue="gaps"
    )
    sections.append(
        {
            "id": "lacunes",
            "kind": "gaps",
            "heading": "Lacunes déclarées et perspectives",
            "lead": "Limites explicitement formulées par les auteurs — point de départ pour justifier une nouvelle étude.",
            "evidence": gaps_evidence,
        }
    )

    # 4. statistiques et tableau d'évidence ---------------------------------- #
    year_hist: Counter[int] = Counter(y for y in years)
    top_sources = sorted(usable, key=lambda r: r["score"], reverse=True)[:10]

    review = {
        "kind": "literature_review",
        "title": f"Revue de littérature — {query}",
        "query": query,
        "stats": {
            "n_sources": len(usable),
            "n_retrieved": len(records),
            "n_with_abstract": sum(1 for r in records if r.get("abstract")),
            "year_min": min(years) if years else None,
            "year_max": max(years) if years else None,
            "total_citations": total_cit,
            "databases": dict(dbs),
            "n_themes": len(theme_meta),
        },
        "themes": theme_meta,
        "sections": sections,
        "year_histogram": sorted(year_hist.items()),
        "sources": sorted(usable, key=lambda r: r["n"]),
        "top_sources": top_sources,
        "notes": [
            "Synthèse extractive : chaque phrase d'évidence est un extrait verbatim d'un abstract indexé.",
            "Les phrases de cadrage sont calculées à partir des métadonnées du corpus (volume, années, citations).",
            "Aucune référence n'est inventée : toutes les entrées proviennent d'OpenAlex, arXiv ou PubMed.",
            "À relire avant usage : vérifier les citations clés, les méthodes et les affirmations statistiques.",
        ],
    }
    # 5. rédaction : texte continu argumenté au-dessus des preuves ----------- #
    return synth.write(review, query)
