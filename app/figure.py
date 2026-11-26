"""Génération de figures (SVG) à partir du corpus : carte thématique, chronologie."""
from __future__ import annotations

import math
import re
from typing import Any

PAPER = "#FAF8F4"
INK = "#17150F"
GREY = "#6B6660"
LINE = "#E2DCD1"
PALETTE = ["#2E5D4F", "#B8573A", "#7C6A9B", "#3D6E93", "#9A7B4F", "#57735A"]


def _esc(text: str) -> str:
    return (
        (text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _wrap(text: str, width: int) -> list[str]:
    words, lines, cur = text.split(), [], ""
    for w in words:
        if len(cur) + len(w) + 1 <= width:
            cur = f"{cur} {w}".strip()
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def thematic_map(review: dict[str, Any], width: int = 1200, height: int | None = None) -> str:
    """Carte du corpus : un bloc par axe, un point par article (taille = citations).

    La hauteur est calculée automatiquement d'après le nombre de points à placer ;
    le paramètre `height` n'est conservé que pour compatibilité d'appel.
    """
    themes = review["themes"][:6] or [{
        "label": "Corpus",
        "size": len(review["sources"]),
        "paper_ids": [s["n"] for s in review["sources"]],
    }]
    by_n = {s["n"]: s for s in review["sources"]}
    years = [s["year"] for s in review["sources"] if s.get("year")]
    y_min, y_max = (min(years), max(years)) if years else (None, None)

    cols = 2 if len(themes) > 1 else 1
    n_rows = math.ceil(len(themes) / cols)
    pad = 56
    gap = 26
    cw = (width - 2 * pad - gap * (cols - 1)) / cols

    per_row = max(1, int((cw - 52) // 36))
    max_points = max((len(t.get("paper_ids", [])[:12]) for t in themes), default=1)
    dot_rows = max(1, math.ceil(max_points / per_row))
    ch = 118 + dot_rows * 38
    height = int(120 + n_rows * ch + (n_rows - 1) * gap + 52)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" font-family="Georgia, serif">',
        f'<rect width="{width}" height="{height}" fill="{PAPER}"/>',
        f'<text x="{pad}" y="58" font-size="30" fill="{INK}" font-weight="bold">Carte thématique du corpus</text>',
        f'<text x="{pad}" y="88" font-size="14" fill="{GREY}" font-family="Arial, sans-serif">'
        f'{len(review["sources"])} sources · {len(themes)} axes · fenêtre {y_min or "—"}–{y_max or "—"} · '
        f'taille du point = citations</text>',
        f'<text x="{width - pad}" y="58" font-size="12" fill="{GREY}" text-anchor="end" font-family="Arial, sans-serif">Scholia</text>',
    ]

    for ti, theme in enumerate(themes):
        col, row = ti % cols, ti // cols
        x = pad + col * (cw + gap)
        y = 120 + row * (ch + gap)
        color = PALETTE[ti % len(PALETTE)]
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{cw:.1f}" height="{ch:.1f}" rx="10" fill="#FFFFFF" stroke="{LINE}"/>')
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="4" height="{ch:.1f}" fill="{color}"/>')

        label_lines = _wrap(theme["label"], 34)[:2]
        for li, line in enumerate(label_lines):
            parts.append(
                f'<text x="{x + 22:.1f}" y="{y + 34 + li * 24:.1f}" font-size="19" fill="{INK}" font-weight="bold">{_esc(line)}</text>'
            )
        meta = f'{theme.get("size", 0)} articles'
        if theme.get("year_min"):
            meta += f' · {theme["year_min"]}–{theme["year_max"]}'
        meta += f' · cit. moy. {theme.get("mean_citations", 0)}'
        parts.append(
            f'<text x="{x + 22:.1f}" y="{y + 34 + len(label_lines) * 24 + 6:.1f}" font-size="12" fill="{GREY}" font-family="Arial, sans-serif">{_esc(meta)}</text>'
        )

        ids = theme.get("paper_ids", [])[:12]
        cx0 = x + 26
        cy0 = y + 34 + len(label_lines) * 24 + 34
        avail_w = cw - 52
        if ids:
            step = avail_w / per_row
            for pi, n in enumerate(ids):
                src = by_n.get(n, {})
                r = 4 + min(9, math.sqrt(max(0, src.get("citations", 0))) * 0.9)
                px = cx0 + r + (pi % per_row) * step
                py = cy0 + r + (pi // per_row) * 38
                parts.append(
                    f'<g><circle cx="{px:.1f}" cy="{py:.1f}" r="{r:.1f}" fill="{color}" opacity="0.85"/>'
                    f'<title>[{n}] {_esc(src.get("title", ""))[:180]} ({src.get("year") or "s.d."})</title></g>'
                )
        else:
            parts.append(
                f'<text x="{cx0:.1f}" y="{cy0 + 16:.1f}" font-size="12" fill="{GREY}" font-family="Arial, sans-serif">Aucun article isolé</text>'
            )

    parts.append(
        f'<text x="{pad}" y="{height - 18}" font-size="11" fill="{GREY}" font-family="Arial, sans-serif">'
        f'Figure générée à partir des métadonnées réelles du corpus (OpenAlex / arXiv / PubMed). '
        f'Chaque point renvoie à sa notice dans l’onglet Sources.</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def timeline(review: dict[str, Any], width: int = 1200, height: int = 420) -> str:
    hist = review.get("year_histogram") or []
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" height="{height}" font-family="Georgia, serif">',
        f'<rect width="{width}" height="{height}" fill="{PAPER}"/>',
        f'<text x="56" y="52" font-size="24" fill="{INK}" font-weight="bold">Production scientifique par année</text>',
    ]
    if not hist:
        parts.append("</svg>")
        return "\n".join(parts)
    max_c = max(c for _, c in hist) or 1
    pad_l, pad_b, pad_t = 56, 56, 90
    bar_w = (width - 2 * pad_l) / max(1, len(hist))
    for i, (year, count) in enumerate(hist):
        h = (height - pad_b - pad_t) * count / max_c
        x = pad_l + i * bar_w + bar_w * 0.18
        y = height - pad_b - h
        parts.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bar_w * 0.64:.1f}" height="{h:.1f}" rx="3" fill="#2E5D4F" opacity="{0.55 + 0.45 * count / max_c:.2f}"/>')
        parts.append(f'<text x="{x + bar_w * 0.32:.1f}" y="{y - 8:.1f}" font-size="12" fill="{GREY}" text-anchor="middle" font-family="Arial, sans-serif">{count}</text>')
        parts.append(f'<text x="{x + bar_w * 0.32:.1f}" y="{height - pad_b + 20:.1f}" font-size="11" fill="{GREY}" text-anchor="middle" font-family="Arial, sans-serif">{year}</text>')
    parts.append(f'<line x1="{pad_l}" y1="{height - pad_b}" x2="{width - pad_l}" y2="{height - pad_b}" stroke="{LINE}"/>')
    parts.append("</svg>")
    return "\n".join(parts)
