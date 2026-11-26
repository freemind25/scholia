"""Analyse de données du corpus : statistiques descriptives et graphiques SVG.

Les calculs portent sur les notices réellement lues (années, citations, base de
provenance, revues) : aucune donnée simulée.
"""
from __future__ import annotations

import csv
import io
import statistics
from collections import Counter
from typing import Any

PAPER = "#FAF8F4"
INK = "#17150F"
ACCENT = "#2E5D4F"
TERRA = "#B8573A"
GOLD = "#9A7B4F"
MUTED = "#6B6660"


def _bar_chart(title: str, pairs: list[tuple[str, float]], *, unit: str = "", color: str = ACCENT) -> str:
    """Histogramme vertical minimaliste, sans dépendance externe."""
    width, height = 900, 420
    pad_l, pad_b, pad_t = 70, 70, 46
    plot_w, plot_h = width - pad_l - 30, height - pad_b - pad_t
    top = max([v for _k, v in pairs] or [1]) or 1
    n = max(1, len(pairs))
    slot = plot_w / n
    bar_w = min(64, slot * 0.62)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
        f'font-family="DejaVu Sans, Helvetica, sans-serif">',
        f'<rect width="{width}" height="{height}" fill="{PAPER}"/>',
        f'<text x="{pad_l}" y="26" font-size="17" fill="{INK}" font-weight="bold">{title}</text>',
    ]
    # axe + graduations
    parts.append(f'<line x1="{pad_l}" y1="{height - pad_b}" x2="{width - 20}" y2="{height - pad_b}" stroke="{MUTED}" stroke-width="1"/>')
    for tick in range(1, 4):
        y = height - pad_b - plot_h * tick / 3
        val = top * tick / 3
        parts.append(f'<line x1="{pad_l - 6}" y1="{y:.0f}" x2="{width - 20}" y2="{y:.0f}" stroke="#E3DCCE" stroke-width="1"/>')
        parts.append(f'<text x="{pad_l - 12}" y="{y + 4:.0f}" font-size="11" fill="{MUTED}" text-anchor="end">{val:.0f}</text>')
    for i, (label, value) in enumerate(pairs):
        h = 0 if not top else plot_h * value / top
        x = pad_l + i * slot + (slot - bar_w) / 2
        y = height - pad_b - h
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w:.1f}" height="{h:.1f}" fill="{color}" rx="3"/>')
        shown = f"{value:.0f}{unit}"
        parts.append(f'<text x="{x + bar_w / 2:.1f}" y="{y - 8:.1f}" font-size="12" fill="{INK}" text-anchor="middle">{shown}</text>')
        parts.append(f'<text x="{x + bar_w / 2:.1f}" y="{height - pad_b + 22}" font-size="11" fill="{MUTED}" '
                     f'text-anchor="middle">{label}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def _hist_pairs(review: dict[str, Any]) -> list[tuple[int, int]]:
    """year_histogram est une liste de couples (année, effectif) dans la revue."""
    hist = review.get("year_histogram") or []
    if isinstance(hist, dict):
        return sorted(((int(y), int(n)) for y, n in hist.items()))
    return sorted(((int(y), int(n)) for y, n in hist))


def year_chart(review: dict[str, Any]) -> str:
    pairs = [(str(y), float(n)) for y, n in _hist_pairs(review)]
    return _bar_chart("Publications par année", pairs[-14:], color=ACCENT)


def database_chart(review: dict[str, Any]) -> str:
    counts = Counter()
    for src in review.get("sources") or []:
        for db in (src.get("source_db") or "—").split(" + "):
            counts[db] += 1
    pairs = [(db, float(n)) for db, n in counts.most_common(6)]
    return _bar_chart("Sources par base", pairs, color=TERRA)


def citations_chart(review: dict[str, Any]) -> str:
    buckets = Counter()
    for src in review.get("sources") or []:
        c = src.get("citations") or 0
        key = ("0" if c == 0 else "1–9" if c < 10 else "10–99" if c < 100 else
               "100–999" if c < 1000 else "1 000+")
        buckets[key] += 1
    order = ["0", "1–9", "10–99", "100–999", "1 000+"]
    pairs = [(k, float(buckets.get(k, 0))) for k in order]
    return _bar_chart("Distribution des citations", pairs, color=GOLD)


def analyse(review: dict[str, Any], query: str) -> dict[str, Any]:
    sources = review.get("sources") or []
    st = review["stats"]
    cites = [s.get("citations") or 0 for s in sources]
    years = [s.get("year") for s in sources if s.get("year")]

    hist = _hist_pairs(review)
    db_counts = Counter()
    db_cites = Counter()
    for src in sources:
        for db in (src.get("source_db") or "—").split(" + "):
            db_counts[db] += 1
            db_cites[db] += src.get("citations") or 0
    venues = Counter((s.get("venue") or "—") for s in sources)

    median = statistics.median(cites) if cites else 0
    mean = statistics.fmean(cites) if cites else 0
    recent = sum(1 for y in years if y and y >= (max(years) - 2)) if years else 0

    tables = [
        {
            "heading": "Statistiques descriptives",
            "columns": ["Indicateur", "Valeur"],
            "rows": [
                ["Sources lues", st["n_sources"]],
                ["Fenêtre temporelle", f"{st['year_min']}–{st['year_max']}"],
                ["Citations cumulées", f"{st['total_citations']:,}".replace(",", " ")],
                ["Citations — moyenne", f"{mean:.1f}"],
                ["Citations — médiane", f"{median:.1f}"],
                ["Citations — maximum", max(cites) if cites else 0],
                ["Années couvertes", len(hist)],
                ["Sources par année active", f"{len(sources) / max(1, len(hist)):.1f}"],
                ["Sources des 3 dernières années", f"{recent} ({100 * recent / max(1, len(years)):.0f} %)"],
            ],
        },
        {
            "heading": "Par base bibliographique",
            "columns": ["Base", "Sources", "Citations cumulées"],
            "rows": [[db, db_counts[db], db_cites[db]] for db in db_counts],
        },
        {
            "heading": "Publications par année",
            "columns": ["Année", "Sources"],
            "rows": [[y, n] for y, n in hist],
        },
        {
            "heading": "Revues les plus représentées",
            "columns": ["Revue", "Sources"],
            "rows": [[v, n] for v, n in venues.most_common(8)],
        },
        {
            "heading": "Sources les plus citées",
            "columns": ["[n]", "Titre", "Année", "Citations"],
            "rows": [
                [s["n"], (s.get("title") or "")[:70], s.get("year") or "—", s.get("citations") or 0]
                for s in sorted(sources, key=lambda s: s.get("citations") or 0, reverse=True)[:8]
            ],
        },
    ]

    return {
        "title": f"Analyse de données — {query}",
        "lead": (f"Statistiques descriptives calculées sur {st['n_sources']} notices lues entre "
                 f"{st['year_min']} et {st['year_max']}. "
                 "Aucune imputation : les valeurs manquantes sont exclues."),
        "sections": [
            {
                "heading": "Lecture des chiffres",
                "bullets": [
                    f"Médiane {median:.0f} citations contre moyenne {mean:.1f} : "
                    + ("distribution fortement asymétrique, quelques travaux très cités tirent la moyenne."
                       if mean > median * 1.5 else "distribution relativement équilibrée."),
                    f"{recent} sources datent des trois dernières années "
                    f"({100 * recent / max(1, len(years)):.0f} % du corpus) — "
                    + ("corpus à jour." if recent / max(1, len(years)) > 0.3 else "corpus plutôt ancien : élargir la fenêtre récente."),
                    "Les graphiques sont exportables (SVG) et les données brutes en CSV pour retraitement "
                    "dans R, Python ou Excel.",
                ],
            }
        ],
        "extras": {
            "kind": "stats",
            "tables": tables,
            "charts": [
                {"heading": "Publications par année", "route": "years"},
                {"heading": "Sources par base", "route": "databases"},
                {"heading": "Distribution des citations", "route": "citations"},
            ],
        },
        "references": [],
    }


def sources_csv(review: dict[str, Any]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["n", "titre", "annee", "auteurs", "revue", "base", "doi", "citations", "url"])
    for s in review.get("sources") or []:
        writer.writerow([
            s.get("n"), s.get("title"), s.get("year"),
            "; ".join((s.get("authors") or [])[:6]), s.get("venue"),
            s.get("source_db"), s.get("doi"), s.get("citations"), s.get("url"),
        ])
    return buf.getvalue().encode("utf-8")
