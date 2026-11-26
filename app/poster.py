"""Poster académique : gabarit trois colonnes, rendu vectoriel SVG et raster PNG.

Une seule description de mise en page (`_layout`) alimente les deux rendus, pour
que l'aperçu SVG et le PNG exporté soient identiques au pixel près.
"""
from __future__ import annotations

import io
from html import escape
from typing import Any

from PIL import Image, ImageDraw, ImageFont

PAPER = "#FAF8F4"
INK = "#17150F"
ACCENT = "#2E5D4F"
TERRA = "#B8573A"
GOLD = "#9A7B4F"
MUTED = "#6B6660"

W, H = 2400, 1697
FONTS = {
    "serif": "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
    "serif-bold": "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
    "sans": "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "sans-bold": "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "sans-italic": "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf",
}


def _font(name: str, size: int) -> ImageFont.FreeTypeFont:
    try:
        return ImageFont.truetype(FONTS[name], size)
    except OSError:  # pragma: no cover - environnement sans DejaVu
        return ImageFont.load_default()


# --------------------------------------------------------------------------- #
# contenu
# --------------------------------------------------------------------------- #
def build_poster(review: dict[str, Any], query: str) -> dict[str, Any]:
    st = review["stats"]
    themes = review["themes"]

    def evidence(kind: str, n: int) -> list[dict[str, Any]]:
        sec = next((s for s in review["sections"] if s.get("kind") == kind), {})
        return (sec.get("evidence") or [])[:n]

    def prose(kind: str, limit: int) -> str:
        """Reprend la rédaction de la revue, coupée sur une phrase complète."""
        sec = next((s for s in review["sections"] if s.get("kind") == kind), {})
        text = " ".join(sec.get("paragraphs") or []).strip()
        if not text:
            return ""
        if len(text) <= limit:
            return text
        cut = text[:limit]
        end = max(cut.rfind(". "), cut.rfind(" ["))
        return (cut[: end + 1] if end > 60 else cut.rsplit(" ", 1)[0] + "…").strip()

    columns: list[dict[str, Any]] = []

    columns.append({
        "heading": "Problème et contribution",
        "blocks": [
            {"type": "p", "text": prose("intro", 420) or
                f"Cette synthèse cartographie « {query} » à partir de "
                f"{st['n_sources']} publications indexées ({st['year_min']}–{st['year_max']}). "
                f"Elle identifie {st['n_themes']} axes de littérature et signale les lacunes déclarées."},
            {"type": "li", "items": [
                f"{st['n_sources']} sources lues, {st['total_citations']} citations cumulées",
                "Bases interrogées : OpenAlex, arXiv, PubMed",
                "Axes : " + " · ".join(t["label"] for t in themes),
            ]},
            {"type": "ev", "items": evidence("intro", 2)},
        ],
    })

    columns.append({
        "heading": "Méthode",
        "blocks": [
            {"type": "p", "text": prose("methods", 380) or
                "Recherche fédérée, lecture des abstracts, regroupement thématique par recouvrement "
                "lexical, puis sélection d'extraits verbatim cités : chaque énoncé du poster renvoie à "
                "une source numérotée."},
            {"type": "ev", "items": evidence("methods", 2)},
            {"type": "li", "items": [
                f"« {t['label']} » — {t['size']} travaux, {t['mean_citations']:.0f} citations en moyenne"
                for t in themes[:4]
            ]},
        ],
    })

    columns.append({
        "heading": "Résultats et limites",
        "blocks": [
            {"type": "p", "text": prose("results", 360)},
            {"type": "ev", "items": evidence("results", 2)},
            {"type": "p", "text": prose("gaps", 300) or "Limites déclarées par les auteurs du corpus :"},
            {"type": "ev", "items": evidence("gaps", 2)},
        ],
    })

    refs = (review.get("sources") or [])[:4]
    footer = " · ".join(
        f"[{r['n']}] {(r.get('authors') or ['—'])[0].split()[-1]} {r.get('year') or 's. d.'}"
        for r in refs
    )

    title = query.strip()
    title = title[0].upper() + title[1:] if title else "Poster académique"

    return {
        "title": title[:110],
        "subtitle": (f"{st['n_sources']} sources · {st['year_min']}–{st['year_max']} · "
                     f"{st['n_themes']} axes · {st['total_citations']} citations"),
        "byline": "Synthèse générée par Scholia — OpenAlex · arXiv · PubMed",
        "columns": columns,
        "footer": footer,
        "size": [W, H],
    }


# --------------------------------------------------------------------------- #
# mise en page commune (ops)
# --------------------------------------------------------------------------- #
def _wrap(text: str, font: ImageFont.FreeTypeFont, max_width: float, probe: ImageDraw.ImageDraw) -> list[str]:
    words, lines, line = text.split(), [], ""
    for word in words:
        candidate = (line + " " + word).strip()
        if probe.textlength(candidate, font=font) <= max_width or not line:
            line = candidate
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def _layout(poster: dict[str, Any]) -> list[tuple]:
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    ops: list[tuple] = [("rect", 0, 0, W, H, PAPER)]

    # bandeau de titre
    ops.append(("rect", 0, 0, W, 300, INK))
    ops.append(("rect", 0, 300, W, 8, TERRA))
    x, y = 90, 62
    for line in _wrap(poster["title"], _font("serif-bold", 76), W - 180, probe)[:2]:
        ops.append(("text", x, y, line, 76, "serif-bold", "#FAF8F4"))
        y += 92
    ops.append(("text", x, y + 6, poster["subtitle"], 33, "sans", GOLD))
    byline_font = _font("sans", 25)
    byline_w = probe.textlength(poster["byline"], font=byline_font)
    ops.append(("text", max(x, W - 90 - byline_w), y + 6, poster["byline"], 25, "sans", "#D9D2C4"))

    # trois colonnes
    col_w, gap, top = 700, 70, 360
    for ci, column in enumerate(poster["columns"][:3]):
        cx = 90 + ci * (col_w + gap)
        cy = top
        ops.append(("rect", cx, cy, col_w, 66, ACCENT))
        ops.append(("text", cx + 24, cy + 16, column["heading"], 34, "sans-bold", "#FAF8F4"))
        cy += 96
        for block in column["blocks"]:
            if block["type"] == "p":
                for line in _wrap(block["text"], _font("sans", 26), col_w, probe):
                    ops.append(("text", cx, cy, line, 26, "sans", INK))
                    cy += 35
                cy += 12
            elif block["type"] == "li":
                for item in block["items"]:
                    lines = _wrap(item, _font("sans", 25), col_w - 30, probe)
                    ops.append(("rect", cx + 2, cy + 9, 10, 10, TERRA))
                    for line in lines:
                        ops.append(("text", cx + 28, cy, line, 25, "sans", INK))
                        cy += 32
                    cy += 4
                cy += 10
            else:  # extraits cités
                for ev in block["items"]:
                    tag = "[" + ", ".join(str(c) for c in ev.get("cites", [])) + "]"
                    lines = _wrap(f"« {ev['text'].strip()} » {tag}", _font("sans", 23), col_w - 24, probe)
                    ops.append(("rect", cx, cy - 4, 3, len(lines) * 30 + 6, GOLD))
                    for line in lines:
                        ops.append(("text", cx + 16, cy, line, 23, "sans-italic", "#3A362E"))
                        cy += 30
                    cy += 16

    # pied de page
    ops.append(("rect", 0, H - 92, W, 92, "#EFEAE0"))
    ops.append(("text", 90, H - 62, "Références clés — " + poster["footer"], 22, "sans", MUTED))
    ops.append(("text", W - 620, H - 62, "Scholia · synthèse extractive citée", 22, "sans", ACCENT))
    return ops


# --------------------------------------------------------------------------- #
# rendus
# --------------------------------------------------------------------------- #
def to_svg(poster: dict[str, Any]) -> str:
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
        f'viewBox="0 0 {W} {H}" font-family="DejaVu Sans, Helvetica, Arial, sans-serif">'
    ]
    for op in _layout(poster):
        if op[0] == "rect":
            _, x, y, w, h, fill = op
            parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{fill}"/>')
        elif op[0] == "line":
            _, x1, y1, x2, y2, color, width = op
            parts.append(f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{color}" stroke-width="{width}"/>')
        else:
            _, x, y, text, size, face, color = op
            weight = "bold" if "bold" in face else "normal"
            family = "DejaVu Serif, Georgia, serif" if "serif" in face else "DejaVu Sans, Helvetica, sans-serif"
            style = ' font-style="italic"' if "italic" in face or face == "sans-italic" else ""
            # largeur verrouillée : le navigateur substitue souvent la police, ce qui
            # provoquerait des chevauchements si le retour à la ligne dépendait de ses métriques
            width = probe.textlength(text, font=_font(face, size))
            parts.append(
                f'<text x="{x}" y="{y + size}" font-size="{size}" font-weight="{weight}" '
                f'font-family="{family}"{style} fill="{color}" textLength="{width:.1f}" '
                f'lengthAdjust="spacingAndGlyphs">{escape(text)}</text>'
            )
    parts.append("</svg>")
    return "\n".join(parts)


def to_png(poster: dict[str, Any], scale: float = 1.0) -> bytes:
    width, height = int(W * scale), int(H * scale)
    img = Image.new("RGB", (width, height), PAPER)
    draw = ImageDraw.Draw(img)
    cache: dict[tuple[str, int], ImageFont.FreeTypeFont] = {}
    for op in _layout(poster):
        if op[0] == "rect":
            _, x, y, w, h, fill = op
            draw.rectangle([x * scale, y * scale, (x + w) * scale, (y + h) * scale], fill=fill)
        elif op[0] == "line":
            _, x1, y1, x2, y2, color, w = op
            draw.line([x1 * scale, y1 * scale, x2 * scale, y2 * scale], fill=color, width=max(1, int(w * scale)))
        else:
            _, x, y, text, size, face, color = op
            key = (face, size)
            if key not in cache:
                cache[key] = _font(face, int(size * scale))
            draw.text((x * scale, y * scale), text, font=cache[key], fill=color)
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=True)
    return buf.getvalue()
