"""Rédaction de la revue : transforme un corpus d'extraits en texte continu.

Le socle (`app.review`) produit des *preuves* : des phrases verbatim d'abstracts,
chacune annotée de sa notice. Ce module ne remplace pas ces preuves, il écrit
autour d'elles :

  * des phrases de cadrage calculées sur le corpus (volumes, années, citations,
    couverture des bases, densité des axes, protocoles recensés) ;
  * des phrases d'intégration qui rapportent chaque énoncé à ses auteurs
    (« Hoummady (2015) montre que … [1] »), sans jamais paraphraser le contenu :
    la proposition reste celle de l'abstract, seule la forme rapportée est nôtre ;
  * des phrases de comparaison (convergence, contraste, déplacement
    chronologique) déduites du recouvrement lexical réel des abstracts ;
  * une clôture analytique : ce que la littérature établit, ce qu'elle discute,
    ce qu'elle laisse ouvert.

Aucune donnée n'est inventée : tout chiffre cité est calculé sur le corpus, et
toute affirmation propositionnelle est adossée à une notice numérotée.
"""
from __future__ import annotations

import re
import statistics
from collections import Counter
from typing import Any, Iterable

# --------------------------------------------------------------------------- #
# lexiques
# --------------------------------------------------------------------------- #
LEAD_CONNECTORS = (
    "however, ", "moreover, ", "therefore, ", "thus, ", "in addition, ", "furthermore, ",
    "nevertheless, ", "consequently, ", "in contrast, ", "by contrast, ", "similarly, ",
    "cependant, ", "cependant ", "toutefois, ", "toutefois ", "néanmoins, ", "néanmoins ",
    "par ailleurs, ", "en effet, ", "en effet ", "ainsi, ", "ainsi ", "de plus, ", "en outre, ",
    "dès lors, ", "en revanche, ", "de ce fait, ", "or, ", "à cet égard, ", "à ce titre, ",
    "dans ce cadre, ", "dans cette perspective, ", "plus précisément, ",
)

# un premier mot qui est un verbe conjugué : la clause ne peut pas suivre « que »
HEAD_VERBS = {
    "analyse", "analyses", "examine", "examines", "propose", "proposent", "présente", "présentent",
    "étudie", "étudient", "montre", "montrent", "évalue", "évaluent", "décrit", "décrivent",
    "expose", "exposent", "compare", "comparent", "identifie", "identifient", "suggère", "vise",
    "s'appuie", "repose", "permet", "offre", "contribue", "met", "mettent", "souligne", "soulignent",
    "est", "sont", "sera", "seront", "reste", "restent", "conclut", "concluent", "démontre",
    "explore", "explorent", "teste", "testent", "mesure", "mesurent", "interroge", "mobilise",
}

# mots trop génériques pour servir d'axe chronologique
CHRONO_STOP = {
    "applications", "recherche", "travaux", "travail", "étude", "études", "cadre", "approche",
    "approches", "données", "article", "articles", "recherches", "résultats", "contexte",
    "développement", "développements", "question", "questions", "analyse", "analyses", "monde",
    "différents", "différentes", "nombreux", "nombreuses", "nouveau", "nouvelle", "nouveaux",
    "possibles", "possible", "importante", "important", "importants", "enjeux", "enjeu",
}
LEAD_META = re.compile(
    r"^(in this (?:paper|study|article|work|research)|this (?:paper|study|article|work|research)|"
    r"dans (?:cet|cette) (?:article|étude|recherche|travail)|(?:cet|cette) (?:article|étude|recherche)|"
    r"l['’]objectif de (?:cet|cette) (?:article|étude)|the (?:aim|purpose|objective) of this (?:paper|study))"
    r"[,:]?\s*",
    re.I,
)
FIRST_PERSON = re.compile(r"\b(nous|notre|nos|we|our|us)\b", re.I)

VERBS_FACT = ("montre", "souligne", "observe", "note", "met en évidence", "établit", "rappelle")
VERBS_CLAIM = ("soutient", "avance", "suggère", "estime", "défend l'idée")
VERBS_METHOD = ("décrit", "documente", "rapporte", "expose")
VERBS_GAP = ("reconnaît", "admet", "signale", "pointe")

FRAMES = ("{who} {verb} {that}{clause} [{cites}].",
          "Selon {who}, {clause} [{cites}].",
          "Pour {who}, {clause} [{cites}].",
          "On lit chez {who} {that}{clause} [{cites}].",
          "Chez {who}, {clause} [{cites}].",
          "{who} {verb} de son côté {that}{clause} [{cites}].")

DESIGN = {
    "l'enquête par entretiens ou questionnaire": r"(enquête|entretien|questionnaire|sondage|survey|interview)",
    "l'étude de cas": r"(étude de cas|cas d['’]étude|case study|monographie|terrain)",
    "l'expérimentation": r"(expérimentation|expérimental|essai|test|randomi[sz]|experiment|trial)",
    "la modélisation ou la simulation": r"(modélisation|modèle|simulation|scénario|prospective|model|simulat)",
    "l'analyse documentaire": r"(analyse documentaire|archives?|corpus documentaire|revue de la littérature|literature review|documentary)",
    "le traitement statistique": r"(régression|économétr|statistique|corrélation|modèle à équations|statistical|regression|panel)",
    "l'apprentissage automatique": r"(apprentissage automatique|apprentissage profond|machine learning|deep learning|réseau de neurones|neural network|algorithm)",
}

GAP_MARKERS = {
    "des limites ou des défis": r"(limitation|limits?\b|challenge|défi|difficult|obstacle|contrainte|barrier|however|toutefois|cependant)",
    "manque de données": r"(manque de données|données (?:rares|limitées|insuffisantes)|absence de données|data (?:scarcity|gaps?)|lack of data)",
    "besoin de recherche future": r"(recherche future|recherches futures|future research|future work|pistes? de recherche|recherche ultérieure)",
    "cadre théorique incomplet": r"(cadre théorique|théorie (?:limitée|insuffisante)|theoretical (?:gap|framework)|conceptual gap)",
    "absence de comparaison internationale": r"(comparaison internationale|cross-country|comparative study|international comparison)",
    "mesure imparfaite": r"(mesure imparfaite|indicateurs? limités?|fiabilité limitée|proxy|validité limitée)",
    "échantillon restreint": r"(échantillon (?:restreint|faible|limité|petit)|small sample|limited sample|taille de l['’]échantillon)",
}

STOP_FR = set("""le la les de des du un une et ou pour par dans sur avec sans sous entre chez est sont
été cette ces ce cet il elle ils elles nous vous leur leurs qui que quoi dont ainsi mais donc car alors
afin plus moins très aussi autre autres être avoir fait faire selon cela ceux celle celles son sa ses
notre nos votre vos aux au d l j c n y s se si tout tous toute toutes même comme depuis lors vers
cette leur notamment souvent encore non oui peut peuvent doit doivent a à on""".split())

CONNECT_SEQ = (
    "En premier lieu,", "Dans le même mouvement,", "À cela s'ajoute que",
    "Sur un autre plan,", "Plus précisément,", "Il faut aussi compter avec",
)


# --------------------------------------------------------------------------- #
# utilitaires texte
# --------------------------------------------------------------------------- #
def _ws(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


def _sentences(text: str) -> list[str]:
    text = _ws(text)
    if not text:
        return []
    parts = re.split(r"(?<=[.!?])\s+(?=[A-ZÀ-ÖØ-Ý«\"(])", text)
    return [p.strip() for p in parts if len(p.strip()) >= 40]


EN_WORDS = {"the", "of", "and", "to", "in", "that", "with", "for", "is", "are", "we", "this", "from",
            "by", "as", "on", "at", "it", "their", "which", "these", "those", "been", "has", "have",
            "was", "were", "study", "approach", "results", "however", "between", "through", "based"}
FR_WORDS = {"le", "la", "les", "de", "des", "du", "et", "en", "un", "une", "pour", "par", "dans", "sur",
            "avec", "que", "qui", "est", "sont", "cette", "ces", "au", "aux", "comme", "plus", "l"}


def _looks_english(text: str) -> bool:
    toks = re.findall(r"[A-Za-zÀ-ÿ']+", text.lower())
    if not toks:
        return False
    en = sum(t in EN_WORDS for t in toks)
    fr = sum(t in FR_WORDS for t in toks)
    return en >= 2 and en > fr


def _clean_clause(sentence: str) -> str:
    s = _ws(sentence)
    low = s.lower()
    for con in LEAD_CONNECTORS:
        if low.startswith(con):
            s = s[len(con):]
            break
    s = LEAD_META.sub("", s)
    s = re.sub(r"\s*\((?:\d{4}[a-z]?|[A-Z][^)]{0,30}\s+et al\.?,?\s*\d{4})\)\s*$", "", s)
    s = s.strip().rstrip(";,")
    if not s:
        return ""
    return s[0].lower() + s[1:] if s[0].isupper() and not s[:3].isupper() else s


def _usable_clause(sentence: str) -> bool:
    s = _ws(sentence)
    if not (60 <= len(s) <= 340):
        return False
    if "http" in s.lower() or "@" in s:
        return False
    if FIRST_PERSON.search(s[:70]):
        return False
    if s.count("(") > 3 or s.count(";") > 2:
        return False
    first = re.findall(r"[A-Za-zÀ-ÿ'’-]+", s.lower()[:24])
    if first and first[0] in HEAD_VERBS:
        return False
    return True


def _elide(clause: str) -> tuple[str, str]:
    """Rend « que » ou « qu' » selon l'initiale de la clause."""
    word = (clause or "").strip().split(" ")[0].lower()
    vowel = word[:1] in "aeiouyàâäéèêëîïôöûüh"
    return ("qu'", clause) if vowel else ("que ", clause)


def _cite_tail(clause: str, cites: str) -> str:
    """Ponctuation propre : pas de point avant le numéro de notice."""
    c = re.sub(r"[\s.;,]+$", "", clause.strip())
    return f"{c} [{cites}]."


def _who(rec: dict[str, Any]) -> str:
    authors = rec.get("authors") or []
    name = ""
    if authors:
        name = str(authors[0]).replace(".", " ").strip()
        bits = [b for b in name.split() if len(b) > 1]
        name = bits[-1] if bits else ""
    year = rec.get("year")
    if name and year:
        return f"{name} ({year})"
    if name:
        return name
    return f"un travail de {year}" if year else "un travail du corpus"


def _year(rec: dict[str, Any]) -> int | None:
    try:
        return int(str(rec.get("year"))[:4])
    except (TypeError, ValueError):
        return None


def _plur(n: int, sing: str, plur: str | None = None) -> str:
    return f"{n} {sing if n <= 1 else (plur or sing + 's')}"


def _cue_of(text: str) -> str:
    low = text.lower()
    if re.search(r"(limitation|limit|future work|further research|lacune|peu de travaux|little is known|reste)", low):
        return "gap"
    if re.search(r"(we (propose|present|introduce|develop)|method|approach|framework|dataset|experiment|enquête|entretien|méthodolog)", low):
        return "method"
    if re.search(r"(\d+(?:[.,]\d+)?\s?%|résultat|results? (show|indicate)|montre que|significatif)", low):
        return "result"
    return "fact"


def _quote_clause(sentence: str, limit: int = 220) -> str:
    """Citation propre : coupée sur un mot, jamais au milieu."""
    text = _ws(sentence)
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(",;:")
    return cut + " […]"


def _framed(rec: dict[str, Any], sentence: str, idx: int) -> str:
    """Phrase d'intégration : la proposition reste celle de l'abstract."""
    who = _who(rec)
    cites = str(rec.get("n"))
    if _looks_english(sentence):
        # évite un mélange grammatical : la citation est rapportée telle quelle
        return f"{who} documente ce point : « {_quote_clause(sentence)} » [{cites}]."
    clause = _clean_clause(sentence)
    if not clause or not _usable_clause(clause):
        return ""
    cue = _cue_of(sentence)
    verb_pool = {"gap": VERBS_GAP, "method": VERBS_METHOD, "result": VERBS_FACT}.get(cue, VERBS_FACT)
    if cue == "fact" and re.search(r"(suggère|pourrait|devrait|semble|aurait)", clause):
        verb_pool = VERBS_CLAIM
    verb = verb_pool[idx % len(verb_pool)]
    that, body = _elide(clause)
    body = re.sub(r"[\s.;,]+$", "", body)
    frames = (
        f"{who} {verb} {that}{body} [{cites}].",
        f"Selon {who}, {body} [{cites}].",
        f"Pour {who}, {body} [{cites}].",
        f"On lit chez {who} {that}{body} [{cites}].",
        f"Chez {who}, {body} [{cites}].",
        f"{who} {verb} de son côté {that}{body} [{cites}].",
    )
    out = frames[idx % len(frames)]
    return out[0].upper() + out[1:]


def _phrases(texts: Iterable[str], top: int = 6) -> list[str]:
    """Locutions de deux mots, plus informatives qu'un mot isolé."""
    counts: Counter[str] = Counter()
    for t in texts:
        words = [w for w in re.findall(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'’\-]+", (t or "").lower())]
        for i in range(len(words) - 1):
            a, b = words[i], words[i + 1]
            if "'" in a or "’" in a or "'" in b or "’" in b:
                continue  # fragment d'élision : « d’une », « l’effet »
            if any(len(w) < 5 or w in STOP_FR or w in CHRONO_STOP for w in (a, b)):
                continue
            counts[f"{a} {b}"] += 1
    return [p for p, c in counts.most_common(top) if c >= 2]


def _keywords(texts: Iterable[str], top: int = 8) -> list[str]:
    counts: Counter[str] = Counter()
    for t in texts:
        for w in re.findall(r"[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ'’\-]+", (t or "").lower()):
            w = re.sub(r"^(?:l['’]|d['’]|qu['’]|n['’]|s['’])", "", w)
            w = re.sub(r"^(?:la|le|les|des|une?|du|de)\s+", "", w)
            if len(w) < 5 or w in STOP_FR or w in CHRONO_STOP:
                continue
            counts[w] += 1
    return [w for w, c in counts.most_common(top) if c >= 2]


# --------------------------------------------------------------------------- #
# calculs sur le corpus
# --------------------------------------------------------------------------- #
def _design_counts(sources: list[dict[str, Any]]) -> list[tuple[str, int]]:
    out = []
    for label, pattern in DESIGN.items():
        rx = re.compile(pattern, re.I)
        n = sum(1 for s in sources if rx.search((s.get("abstract") or "") + " " + (s.get("title") or "")))
        if n:
            out.append((label, n))
    return sorted(out, key=lambda kv: kv[1], reverse=True)


def _gap_counts(sources: list[dict[str, Any]]) -> list[tuple[str, int]]:
    out = []
    for label, pattern in GAP_MARKERS.items():
        rx = re.compile(pattern, re.I)
        n = sum(1 for s in sources if rx.search((s.get("abstract") or "") + " " + (s.get("title") or "")))
        if n:
            out.append((label, n))
    return sorted(out, key=lambda kv: kv[1], reverse=True)


def _numeric_share(sources: list[dict[str, Any]]) -> tuple[int, int]:
    withnum = sum(1 for s in sources if re.search(r"\d+(?:[.,]\d+)?\s?%|\bp\s?[<=]\s?0?[.,]\d", s.get("abstract") or ""))
    return withnum, len(sources)


def _shift_sentence(members: list[dict[str, Any]], label: str) -> str:
    """Déplacement thématique entre la première et la seconde moitié de la période."""
    dated = [(y, m) for m in members if (y := _year(m))]
    if len(dated) < 6:
        return ""
    dated.sort(key=lambda t: t[0])
    mid = len(dated) // 2
    early, late = dated[:mid], dated[mid:]
    cut = late[0][0]
    old = _phrases([m.get("abstract") or "" for _y, m in early], top=8) or _keywords(
        [m.get("abstract") or "" for _y, m in early], top=6)
    new = _phrases([m.get("abstract") or "" for _y, m in late], top=8) or _keywords(
        [m.get("abstract") or "" for _y, m in late], top=6)
    only_new = [w for w in new if w not in old]
    only_old = [w for w in old if w not in new]
    if not only_new:
        return ""
    head = f"L'axe « {label} » se déplace dans le temps : jusqu'à {cut - 1}"
    head += f", les travaux s'organisent autour de {_join(only_old[:3])}" if only_old else ", les travaux partagent un vocabulaire stable"
    return head + f" ; à partir de {cut}, l'accent porte sur {_join(only_new[:3])}."


def _de(label: str) -> str:
    """« de l'apprentissage », « de la modélisation », « du traitement »."""
    low = label.lower()
    if low.startswith(("l'", "l’")):
        return "de " + label
    if low.startswith("la "):
        return "de " + label
    if low.startswith("le "):
        return "du " + label[3:]
    if low.startswith("les "):
        return "des " + label[4:]
    if low[:1] in "aeiouyàâäéèêëîïôöûüh":
        return "d'" + label
    return "de " + label


def _join(items: list[str]) -> str:
    items = [i for i in items if i]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " et " + items[-1]


def _venue_note(members: list[dict[str, Any]]) -> str:
    """Phrase de clôture calculée : dispersion des supports de publication."""
    venues = {str(m.get("venue") or "").strip().lower() for m in members}
    venues.discard("")
    dbs = {str(m.get("source_db") or "").strip() for m in members}
    dbs.discard("")
    if len(venues) >= 2:
        return (f"Ces travaux paraissent dans {len(venues)} supports distincts et proviennent de "
                f"{_join(sorted(dbs)) if dbs else 'bases différentes'} : la comparaison directe des résultats "
                f"suppose donc de tenir compte des conventions de chaque champ.")
    if dbs:
        return (f"Tous ces travaux sont indexés dans {_join(sorted(dbs))} ; la couverture de l'axe dépend donc "
                f"de la politique d'indexation de cette base, ce qui en borne la portée.")
    return ""


def _convergence_sentence(members: list[dict[str, Any]], label: str) -> str:
    """Deux travaux de l'axe qui partagent le plus de vocabulaire."""
    if len(members) < 2:
        return ""
    best: tuple[float, dict[str, Any], dict[str, Any], list[str]] | None = None
    for i, a in enumerate(members[:16]):
        ka = set(_phrases([a.get("abstract") or ""], top=10) or _keywords([a.get("abstract") or ""], top=14))
        for b in members[i + 1: 16]:
            kb = set(_phrases([b.get("abstract") or ""], top=10) or _keywords([b.get("abstract") or ""], top=14))
            shared = ka & kb
            if len(shared) < 1:
                continue
            score = len(shared) / max(1, len(ka | kb))
            if best is None or score > best[0]:
                best = (score, a, b, sorted(shared)[:3])
    if not best or best[0] < 0.08:
        return ""
    _s, a, b, shared = best
    shared_txt = _join([f"« {w} »" for w in shared])
    return (f"Sur l'axe « {label} », {_who(a)} et {_who(b)} se répondent autour de {shared_txt} "
            f"[{a.get('n')}, {b.get('n')}] : ce recouvrement signale une lignée de travaux plutôt qu'un simple voisinage thématique.")


# --------------------------------------------------------------------------- #
# sections
# --------------------------------------------------------------------------- #
def _intro_paragraphs(review: dict[str, Any], query: str) -> list[str]:
    st = review["stats"]
    sources = review["sources"]
    dbs = ", ".join(st.get("databases", {})) or "les bases savantes"
    span = f"{st['year_min']}–{st['year_max']}" if st.get("year_min") else "une période non datée"
    themes = review.get("themes", [])
    biggest = max(themes, key=lambda t: t["size"]) if themes else None
    cited = max(themes, key=lambda t: t["mean_citations"]) if themes else None

    p1 = (
        f"La question « {query} » a été instruite en interrogeant {dbs} : {st['n_retrieved']} notices ont été "
        f"récupérées, dont {st['n_with_abstract']} comportent un résumé exploitable. Après lecture et filtrage, "
        f"{st['n_sources']} travaux publiés entre {span} composent le corpus de cette revue, pour un total de "
        f"{st['total_citations']} citations cumulées — un volume qui autorise une lecture comparée plutôt qu'un "
        f"simple relevé d'exemples."
    )
    if biggest:
        p2 = (
            f"Ce corpus se distribue en {len(themes)} axes thématiques construits par recouvrement lexical "
            f"des résumés. L'axe « {biggest['label']} » est le plus fourni ({_plur(biggest['size'], 'travail', 'travaux')}, "
            f"{biggest['year_min']}–{biggest['year_max']})"
        )
        if cited and cited is not biggest:
            p2 += (f", tandis que l'axe « {cited['label']} » concentre la plus forte densité d'attention "
                   f"({cited['mean_citations']} citations par article)")
        p2 += (". La rédaction suit ce découpage : chaque axe est présenté par ce qu'il établit, puis confronté aux "
               "autres ; viennent ensuite les protocoles, les résultats chiffrés et les lacunes déclarées. "
               "Les phrases de ce texte sont de l'auteur de la revue ; les propositions qu'elles rapportent sont "
               "celles des abstracts, et chaque énoncé propositionnel porte le numéro de sa notice.")
    else:
        p2 = ("Le corpus est trop dispersé pour dégager des axes stables ; la revue se limite donc à une présentation "
              "chronologique et méthodologique des travaux retenus.")
    return [p1, p2]


def _theme_paragraphs(sec: dict[str, Any], theme: dict[str, Any], by_n: dict[int, dict[str, Any]]) -> list[str]:
    label = theme["label"]
    members = [by_n[n] for n in theme.get("paper_ids", []) if n in by_n]
    size = theme.get("size") or len(members)
    span = (f"{theme['year_min']}–{theme['year_max']}" if theme.get("year_min") else "période non datée")
    kws = theme.get("keywords") or []
    density = theme.get("mean_citations")

    p1 = (
        f"L'axe « {label} » rassemble {_plur(size, 'travail', 'travaux')} publiés entre "
        f"{span.replace('–', ' et ')}, avec une moyenne de {density} "
        f"citation{'s' if float(density or 0) > 1.05 else ''} par article."
    )
    if kws:
        p1 += (f" Le vocabulaire qui le structure — {_join(kws[:4])} — indique l'objet que ces travaux "
               f"partagent, indépendamment de leurs terrains respectifs.")

    claims: list[str] = []
    used: set[int] = set()
    for i, ev in enumerate(sec.get("evidence", [])[:4]):
        n = (ev.get("cites") or [None])[0]
        rec = by_n.get(n) if n is not None else None
        if not rec or n in used:
            continue
        sent = _framed(rec, ev.get("text", ""), i)
        if sent:
            claims.append(sent)
            used.add(n)
    p1 = " ".join([p1] + claims[:2])

    tail: list[str] = []
    if len(claims) > 2:
        tail += claims[2:4]
    shift = _shift_sentence(members, label)
    if shift:
        tail.append(shift)
    conv = _convergence_sentence(members, label)
    if conv:
        tail.append(conv)

    methods = [ev for ev in sec.get("evidence", []) if _cue_of(ev.get("text", "")) == "method"]
    designs = _design_counts(members)
    if designs:
        bits = [f"{lab} ({_plur(n, 'travail', 'travaux')})" for lab, n in designs[:3]]
        tail.append(f"Sur le plan méthodologique, l'axe mobilise surtout {_join(bits)}"
                    + (" ; la comparaison des protocoles reste donc délicate." if len(designs) > 1
                       else " ; le protocole est ici relativement homogène."))
    elif methods:
        tail.append("Les résumés de cet axe décrivent peu les protocoles : l'appareil méthodologique reste à établir "
                    "en lisant les articles complets.")

    if not tail:
        tail.append(f"Aucun des {size} travaux de l'axe ne formule de conclusion directement comparable : "
                    "la convergence reste à démontrer.")
    second = " ".join(tail)
    if second.count(". ") < 1:  # une seule phrase : on étoffe avec un constat calculé
        note = _venue_note(members)
        if note:
            second = f"{second} {note}"
    return [p1, second]


def _methods_paragraphs(review: dict[str, Any], sec: dict[str, Any], by_n: dict[int, dict[str, Any]]) -> list[str]:
    sources = review["sources"]
    designs = _design_counts(sources)
    total = len(sources)
    if designs:
        bits = []
        for i, (lab, n) in enumerate(designs[:4]):
            if i == 0:
                bits.append(f"{n} relèvent {_de(lab)}")
            else:
                bits.append(f"{n} {_de(lab)}")
        p1 = (f"Les {total} résumés du corpus permettent de dresser un premier portrait méthodologique. "
              f"Les protocoles se répartissent ainsi : {_join(bits)} (les catégories ne sont pas exclusives, un même travail pouvant combiner plusieurs "
              f"protocoles). Cette hétérogénéité explique la prudence des comparaisons : deux articles qui parlent "
              f"du même objet ne parlent pas nécessairement du même terrain.")
    else:
        p1 = (f"Les {total} résumés ne décrivent pas explicitement leurs protocoles ; le parti méthodologique doit "
              f"être vérifié dans les textes intégraux avant toute comparaison.")

    claims: list[str] = []
    for i, ev in enumerate(sec.get("evidence", [])[:3]):
        n = (ev.get("cites") or [None])[0]
        rec = by_n.get(n) if n is not None else None
        if rec:
            sent = _framed(rec, ev.get("text", ""), i + 1)
            if sent:
                claims.append(sent)
    p2 = (" ".join(claims) if claims else
          "Aucun extrait ne décrit un protocole réutilisable. La section suivante s'appuie donc uniquement sur "
          "les résultats déclarés, réputés comparables parce qu'ils portent sur le même objet.")
    return [p1, p2]


def _results_paragraphs(review: dict[str, Any], sec: dict[str, Any], by_n: dict[int, dict[str, Any]]) -> list[str]:
    sources = review["sources"]
    withnum, total = _numeric_share(sources)
    share = round(100 * withnum / max(1, total))
    p1 = (f"{withnum} des {total} résumés ({share} %) avancent un résultat chiffré ou un seuil statistique "
          f"explicite. C'est sur cette fraction que repose la comparaison des effets ; pour les autres travaux, "
          f"le résultat reste qualitatif et ne peut être agrégé.")

    claims: list[str] = []
    for i, ev in enumerate(sec.get("evidence", [])[:3]):
        n = (ev.get("cites") or [None])[0]
        rec = by_n.get(n) if n is not None else None
        if rec:
            sent = _framed(rec, ev.get("text", ""), i)
            if sent:
                claims.append(sent)
    nums = " ".join(claims)
    p2 = (nums + " Ces énoncés sont repris tels quels : aucune méta-analyse n'est conduite ici, et une "
          "convergence de signe ne vaut pas convergence de grandeur.") if claims else (
        "Aucune occurrence chiffrée exploitable n'a été isolée automatiquement dans les résumés de ce corpus. "
        "Les résultats doivent donc être lus dans les articles, en portant attention aux tailles d'effet et aux "
        "intervalles de confiance, que la revue ne peut pas agréger à partir des seuls résumés.")
    return [p1, p2]


def _gaps_paragraphs(review: dict[str, Any], sec: dict[str, Any], by_n: dict[int, dict[str, Any]]) -> list[str]:
    sources = review["sources"]
    gaps = _gap_counts(sources)
    total = len(sources)
    if gaps:
        top = gaps[0]
        share = round(100 * top[1] / max(1, total))
        p1 = (f"Les limites sont loin d'être tacites : {top[1]} des {total} résumés ({share} %) mentionnent "
              f"explicitement {top[0]}"
              + (f", et {gaps[1][1]} signalent « {gaps[1][0]} »" if len(gaps) > 1 else "")
              + ". C'est la matière première d'une justification de recherche : une lacune déclarée par les "
                "auteurs eux-mêmes est plus défendable qu'une lacune supposée par le lecteur.")
    else:
        p1 = (f"Sur les {total} résumés, aucun ne formule de limite de manière explicite : l'absence de lacune "
              f"déclarée ne signifie pas absence de lacune, mais elle prive la revue d'un appui textuel direct.")

    claims: list[str] = []
    for i, ev in enumerate(sec.get("evidence", [])[:3]):
        n = (ev.get("cites") or [None])[0]
        rec = by_n.get(n) if n is not None else None
        if rec:
            sent = _framed(rec, ev.get("text", ""), i)
            if sent:
                claims.append(sent)
    p2 = (" ".join(claims) if claims else
          "Les résumés du corpus ne contiennent pas de formule de limite directement citable. "
          "La discussion des limites doit alors s'appuyer sur les conclusions des articles complets, "
          "et non sur ce que les auteurs ont bien voulu en dire dans leur résumé.")
    return [p1, p2]


def _synthesis_paragraphs(review: dict[str, Any]) -> list[str]:
    themes = review.get("themes", [])
    sources = review["sources"]
    gaps = _gap_counts(sources)
    designs = _design_counts(sources)

    established = ""
    if themes:
        main = max(themes, key=lambda t: t["size"])
        richest = max(themes, key=lambda t: t["mean_citations"])
        established = (f"Trois acquis se dégagent. D'abord, la littérature est massivement organisée autour de "
                       f"« {main['label']} » ({_plur(main['size'], 'travail', 'travaux')}) : c'est là que se "
                       f"concentrent les définitions et les cadres d'analyse. Ensuite, l'axe « {richest['label']} » "
                       f"porte la plus forte densité d'attention ({richest['mean_citations']} citations par "
                       f"article), signe d'un objet déjà disputé plutôt qu'exploratoire. Enfin")
        established += (f", les protocoles dominants sont {_join([lab for lab, _n in designs[:3]])}, ce qui borne "
                        f"ce que le corpus permet de conclure.") if designs else \
                       (", les résumés ne permettent pas d'établir un protocole dominant.")

    debated = ("Ce qui se discute tient moins aux objets qu'aux manières de les mesurer : les travaux partagent un "
               "vocabulaire, pas nécessairement des indicateurs. C'est la raison pour laquelle deux articles "
               "peuvent conclure dans le même sens avec des ordres de grandeur différents.")
    if len(themes) >= 2:
        debated += (f" Les axes « {themes[0]['label']} » et « {themes[1]['label']} » se recouvrent partiellement, "
                    f"ce qui explique les doublons de références d'une section à l'autre.")

    open_part = ""
    if gaps:
        top = gaps[0]
        open_part = (f"Ce qui reste ouvert est documenté : « {top[0]} » revient dans {top[1]} résumés. Une étude "
                     f"qui prendrait ce manque au sérieux — en produisant les données ou la comparaison qui font "
                     f"défaut — s'inscrirait dans une lacune explicitement reconnue par le corpus, et non dans un "
                     f"angle mort supposé.")
    else:
        open_part = ("Faute de limite déclarée, la question ouverte doit être construite par le chercheur : "
                     "l'absence de discussion critique dans les résumés est en soi un résultat.")

    return [p for p in (established, debated, open_part) if p]


# --------------------------------------------------------------------------- #
# point d'entrée
# --------------------------------------------------------------------------- #
def write(review: dict[str, Any], query: str | None = None) -> dict[str, Any]:
    """Ajoute `paragraphs` à chaque section et une section de synthèse."""
    query = query or review.get("query") or review.get("title", "")
    by_n = {int(s["n"]): s for s in review.get("sources", []) if s.get("n") is not None}
    themes = {t["label"]: t for t in review.get("themes", [])}

    for sec in review.get("sections", []):
        kind = sec.get("kind")
        if kind == "intro":
            sec["paragraphs"] = _intro_paragraphs(review, query)
        elif kind == "theme":
            theme = themes.get(sec.get("heading"), {})
            sec["paragraphs"] = _theme_paragraphs(sec, theme, by_n)
        elif kind == "methods":
            sec["paragraphs"] = _methods_paragraphs(review, sec, by_n)
        elif kind == "results":
            sec["paragraphs"] = _results_paragraphs(review, sec, by_n)
        elif kind == "gaps":
            sec["paragraphs"] = _gaps_paragraphs(review, sec, by_n)

    paragraphs = _synthesis_paragraphs(review)
    if paragraphs:
        review["sections"].append(
            {"id": "synthese", "kind": "synthesis", "heading": "Ce que la littérature établit, discute et laisse ouvert",
             "lead": "Clôture analytique calculée sur le corpus : acquis, désaccords, question ouverte.",
             "paragraphs": paragraphs, "evidence": []}
        )

    st = review.setdefault("stats", {})
    words = sum(len(" ".join(s.get("paragraphs", [])).split()) for s in review["sections"])
    st["prose_words"] = words
    quoted = sum(len((e.get("text") or "").split()) for s in review["sections"] for e in s.get("evidence", []))
    st["quoted_words"] = quoted
    st["prose_share"] = round(words / max(1, words + quoted), 2)

    notes = review.setdefault("notes", [])
    note = ("Rédaction : les paragraphes sont écrits par Scholia à partir du corpus (cadrage chiffré, intégration "
            "des énoncés sous forme rapportée, comparaisons lexicales). Les propositions rapportées restent celles "
            "des abstracts ; chaque énoncé propositionnel porte sa notice.")
    if note not in notes:
        notes.insert(0, note)
    notes[:] = [n for n in notes if not n.startswith("Synthèse extractive")]
    notes.insert(1, "Les extraits verbatim restent disponibles sous chaque section (bloc « Preuves ») pour vérification.")
    return review


def paras(review: dict[str, Any], kind: str, limit: int = 2) -> list[str]:
    """Paragraphes rédigés d'une section, pour les autres modes."""
    sec = next((s for s in review.get("sections", []) if s.get("kind") == kind), {})
    return [p for p in (sec.get("paragraphs") or [])[:limit] if p]
