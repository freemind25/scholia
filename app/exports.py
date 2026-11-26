"""Exports : Word (.docx), PowerPoint (.pptx), BibTeX, RIS, Markdown, CSV."""
from __future__ import annotations

import csv
import io
import re
from datetime import datetime
from typing import Any

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor as PRGB
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches as PInches, Pt as PPt

INK = "17150F"
PAPER = "FAF8F4"
ACCENT = "2E5D4F"
ACCENT2 = "B8573A"
GREY = "6B6660"


def _today() -> str:
    return datetime.now().strftime("%d/%m/%Y")


def _short(text: str, n: int) -> str:
    text = re.sub(r"\s+", " ", text or "").strip()
    return text if len(text) <= n else text[: n - 1].rsplit(" ", 1)[0] + "…"


def _bib_key(src: dict[str, Any]) -> str:
    last = (src["authors"][0].split()[-1] if src.get("authors") else "anon").lower()
    last = re.sub(r"[^a-z]", "", last) or "anon"
    word = ""
    for w in re.findall(r"[A-Za-z]{4,}", src.get("title", "")):
        if w.lower() not in {"with", "from", "using", "toward", "towards", "into"}:
            word = w.lower()
            break
    return f"{last}{src.get('year') or 'nd'}{word}"


# --------------------------------------------------------------------------- #
# DOCX
# --------------------------------------------------------------------------- #
def review_to_docx(review: dict[str, Any]) -> bytes:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    style.paragraph_format.space_after = Pt(7)
    style.paragraph_format.line_spacing = 1.25

    for section in doc.sections:
        section.left_margin = Inches(1.05)
        section.right_margin = Inches(1.05)
        section.top_margin = Inches(0.9)
        section.bottom_margin = Inches(0.9)

    def heading(text: str, size: int = 15, color: RGBColor | None = None, space_before: int = 14):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(space_before)
        p.paragraph_format.space_after = Pt(4)
        run = p.add_run(text)
        run.bold = True
        run.font.size = Pt(size)
        run.font.color.rgb = color or RGBColor.from_string(INK)
        return p

    # page de titre
    t = doc.add_paragraph()
    t.paragraph_format.space_after = Pt(2)
    r = t.add_run("SCHOLIA · SYNTHÈSE SOURCÉE")
    r.font.size = Pt(9)
    r.font.bold = True
    r.font.color.rgb = RGBColor.from_string(ACCENT)

    title = doc.add_paragraph()
    tr = title.add_run(review["title"])
    tr.font.size = Pt(24)
    tr.font.bold = True
    tr.font.color.rgb = RGBColor.from_string(INK)

    meta = doc.add_paragraph()
    st = review["stats"]
    meta_run = meta.add_run(
        f"Généré le {_today()} · {st['n_sources']} sources lues · "
        f"{st['year_min'] or '—'}–{st['year_max'] or '—'} · {st['n_themes']} axes thématiques"
    )
    meta_run.font.size = Pt(9.5)
    meta_run.font.color.rgb = RGBColor.from_string(GREY)

    for note in review.get("notes", [])[:2]:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        nr = p.add_run("• " + note)
        nr.font.size = Pt(9)
        nr.font.italic = True
        nr.font.color.rgb = RGBColor.from_string(GREY)

    doc.add_paragraph()

    # sections
    for sec in review["sections"]:
        heading(sec["heading"], 14 if sec["kind"] == "theme" else 15)
        if not sec.get("paragraphs"):
            lead = doc.add_paragraph()
            lead.paragraph_format.space_after = Pt(6)
            lr = lead.add_run(sec["lead"])
            lr.font.size = Pt(10.5)
            lr.font.color.rgb = RGBColor.from_string(GREY)
        # rédaction : texte continu argumenté
        for para in sec.get("paragraphs", []):
            body = doc.add_paragraph()
            body.paragraph_format.space_after = Pt(8)
            body.paragraph_format.line_spacing = 1.3
            run = body.add_run(para)
            run.font.size = Pt(11)
            run.font.color.rgb = RGBColor.from_string(INK)
        if sec.get("paragraphs") and sec["evidence"]:
            lbl = doc.add_paragraph()
            lbl.paragraph_format.space_before = Pt(4)
            lbl.paragraph_format.space_after = Pt(3)
            lw = lbl.add_run("PREUVES VERBATIM")
            lw.font.size = Pt(8)
            lw.font.bold = True
            lw.font.color.rgb = RGBColor.from_string(GREY)
        for ev in sec["evidence"]:
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(6)
            quote = p.add_run(f"« {ev['text']} »")
            quote.font.size = Pt(10.5)
            cite = p.add_run("  " + ", ".join(f"[{c}]" for c in ev["cites"]))
            cite.font.size = Pt(9)
            cite.font.bold = True
            cite.font.color.rgb = RGBColor.from_string(ACCENT)

    # tableau des thèmes
    heading("Axes thématiques du corpus", 15)
    table = doc.add_table(rows=1, cols=4)
    table.style = "Light Grid Accent 1"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    hdr = ["Axe", "Articles", "Années", "Cit. moy."]
    for i, h in enumerate(hdr):
        cell = table.rows[0].cells[i]
        cell.text = h
        for p in cell.paragraphs:
            for run in p.runs:
                run.font.size = Pt(9)
                run.font.bold = True
    for th in review["themes"]:
        row = table.add_row().cells
        values = [
            th["label"],
            str(th["size"]),
            f"{th['year_min'] or '—'}–{th['year_max'] or '—'}",
            str(th["mean_citations"]),
        ]
        for i, v in enumerate(values):
            row[i].text = v
            for p in row[i].paragraphs:
                for run in p.runs:
                    run.font.size = Pt(9)

    # bibliographie
    heading("Références", 15, space_before=18)
    for src in review["sources"]:
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.35)
        p.paragraph_format.first_line_indent = Inches(-0.35)
        p.paragraph_format.space_after = Pt(5)
        num = p.add_run(f"[{src['n']}] ")
        num.font.size = Pt(9.5)
        num.font.bold = True
        body = p.add_run(
            f"{', '.join(src['authors'][:3]) or 'Auteurs inconnus'}"
            f"{' et al.' if len(src['authors']) > 3 else ''} "
            f"({src.get('year') or 's. d.'}). {src['title']}. "
            f"{src.get('venue') or 'Prépublication'}. "
        )
        body.font.size = Pt(9.5)
        if src.get("doi"):
            doi = p.add_run(f"https://doi.org/{src['doi']}")
            doi.font.size = Pt(9)
            doi.font.color.rgb = RGBColor.from_string(ACCENT)
        elif src.get("url"):
            url = p.add_run(src["url"])
            url.font.size = Pt(9)
            url.font.color.rgb = RGBColor.from_string(ACCENT)

    # annexe méthodo
    heading("Annexe — traçabilité", 13, space_before=18)
    for line in [
        "Chaque énoncé de la revue provient d'un abstract indexé ; aucune référence n'est générée de toutes pièces.",
        "Les métadonnées et abstracts ont été récupérés via OpenAlex, arXiv et PubMed (API publiques).",
        f"Fenêtre temporelle du corpus : {st['year_min']}–{st['year_max']} ; bases : "
        + ", ".join(f"{k} ({v})" for k, v in st["databases"].items()) + ".",
        "Avant publication : vérifier les citations, les méthodes et les chiffres contestés.",
    ]:
        p = doc.add_paragraph(style="List Bullet")
        run = p.add_run(line)
        run.font.size = Pt(9)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# --------------------------------------------------------------------------- #
# PPTX
# --------------------------------------------------------------------------- #
def _set_bg(slide, hex_color: str) -> None:
    bg = slide.background
    bg.fill.solid()
    bg.fill.fore_color.rgb = PRGB.from_string(hex_color)


def _tb(slide, x, y, w, h, text, *, size=18, color=INK, bold=False, font="Georgia",
        align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, italic=False, spacing=1.0):
    box = slide.shapes.add_textbox(PInches(x), PInches(y), PInches(w), PInches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = 0
    tf.margin_right = 0
    tf.margin_top = 0
    tf.margin_bottom = 0
    lines = text.split("\n")
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.line_spacing = spacing
        run = p.add_run()
        run.text = line
        f = run.font
        f.size = PPt(size)
        f.bold = bold
        f.italic = italic
        f.name = font
        f.color.rgb = PRGB.from_string(color)
    return box


def _rect(slide, x, y, w, h, hex_color, line=None, radius=True):
    from pptx.enum.shapes import MSO_SHAPE

    shape = slide.shapes.add_shape(
        MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE,
        PInches(x), PInches(y), PInches(w), PInches(h),
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = PRGB.from_string(hex_color)
    if line:
        shape.line.color.rgb = PRGB.from_string(line)
        shape.line.width = PPt(0.75)
    else:
        shape.line.fill.background()
    shape.shadow.inherit = False
    if radius:
        try:
            shape.adjustments[0] = 0.06
        except Exception:
            pass
    return shape


def _notes(slide, text: str) -> None:
    slide.notes_slide.notes_text_frame.text = text


def review_to_pptx(review: dict[str, Any], run_meta: dict[str, Any] | None = None) -> bytes:
    prs = Presentation()
    prs.slide_width = PInches(13.333)
    prs.slide_height = PInches(7.5)
    blank = prs.slide_layouts[6]
    st = review["stats"]

    # --- 1. couverture
    s = prs.slides.add_slide(blank)
    _set_bg(s, INK)
    _tb(s, 0.9, 0.85, 8, 0.4, "SCHOLIA · REVUE SOURCÉE", size=11, color="9FD3C0", bold=True, font="Arial")
    _tb(s, 0.9, 1.5, 11.4, 2.4, review["query"][:1].upper() + review["query"][1:], size=42, color=PAPER, bold=True, spacing=1.05)
    _tb(s, 0.9, 4.05, 9.3, 1.1,
        f"{st['n_sources']} sources lues · {st['year_min'] or '—'}–{st['year_max'] or '—'} · "
        f"{st['n_themes']} axes thématiques · {st['total_citations']:,} citations cumulées".replace(",", " "),
        size=14, color="D7D1C6")
    _rect(s, 0.9, 5.35, 2.2, 0.05, "9FD3C0", radius=False)
    _tb(s, 0.9, 5.65, 10, 0.5, f"Généré le {_today()} · chaque affirmation reliée à sa source", size=11, color="8E887C", font="Arial")
    _notes(s, "Couverture. Rappeler que la synthèse est extractive : les énoncés sont des extraits verbatim des abstracts, référencés.")

    # --- 2. corpus en un coup d'œil
    s = prs.slides.add_slide(blank)
    _set_bg(s, PAPER)
    _tb(s, 0.75, 0.55, 11, 0.55, "Le corpus en un coup d'œil", size=28, bold=True)
    kpis = [
        (f"{st['n_sources']}", "sources lues"),
        (f"{st['n_themes']}", "axes thématiques"),
        (f"{st['year_min'] or '—'}–{st['year_max'] or '—'}", "fenêtre temporelle"),
        (f"{st['total_citations']:,}".replace(",", " "), "citations cumulées"),
    ]
    for i, (big, label) in enumerate(kpis):
        x = 0.75 + i * 3.0
        _rect(s, x, 1.35, 2.75, 1.25, "FFFFFF", line="E2DCD1")
        _tb(s, x + 0.25, 1.55, 2.4, 0.6, big, size=26, bold=True, color=ACCENT)
        _tb(s, x + 0.25, 2.12, 2.4, 0.35, label, size=10.5, color=GREY, font="Arial")
    # graphique natif
    hist = review.get("year_histogram") or []
    if hist:
        cd = CategoryChartData()
        cd.categories = [str(y) for y, _ in hist]
        cd.add_series("Publications", [c for _, c in hist])
        gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, PInches(0.75), PInches(2.95), PInches(7.4), PInches(3.9), cd)
        chart = gf.chart
        chart.has_legend = False
        chart.has_title = True
        chart.chart_title.text_frame.text = "Répartition des publications par année"
        for p in chart.chart_title.text_frame.paragraphs:
            for r in p.runs:
                r.font.size = PPt(11)
                r.font.name = "Arial"
                r.font.color.rgb = PRGB.from_string(GREY)
        plot = chart.plots[0]
        plot.gap_width = 60
        plot.has_data_labels = True
        plot.data_labels.font.size = PPt(9)
        plot.data_labels.font.name = "Arial"
        for i in range(len(cd.categories)):
            pt = plot.series[0].points[i]
            pt.format.fill.solid()
            pt.format.fill.fore_color.rgb = PRGB.from_string(ACCENT if i % 2 == 0 else "4E8574")
        chart.value_axis.visible = False
        chart.value_axis.has_major_gridlines = False
        chart.category_axis.tick_labels.font.size = PPt(9)
        chart.category_axis.tick_labels.font.name = "Arial"
        chart.category_axis.format.line.color.rgb = PRGB.from_string("D8D2C7")

    # bases
    _rect(s, 8.5, 2.95, 4.1, 3.9, "FFFFFF", line="E2DCD1")
    _tb(s, 8.75, 3.2, 3.6, 0.4, "Bases interrogées", size=11, bold=True, font="Arial", color=INK)
    y = 3.7
    for db, count in st["databases"].items():
        _tb(s, 8.75, y, 2.4, 0.3, db, size=12, color=INK)
        _tb(s, 11.1, y, 1.2, 0.3, f"{count}", size=12, color=ACCENT, bold=True, align=PP_ALIGN.RIGHT)
        y += 0.42
    _tb(s, 8.75, 5.9, 3.6, 0.7, "Aucune référence inventée : chaque entrée est indexée dans OpenAlex, arXiv ou PubMed.", size=9, color=GREY, italic=True, font="Arial")

    # --- 3. plan
    s = prs.slides.add_slide(blank)
    _set_bg(s, PAPER)
    _tb(s, 0.75, 0.55, 11, 0.55, "Plan de la revue", size=28, bold=True)
    y = 1.55
    plan_gap = min(0.78, (6.7 - 1.55) / max(1, len(review["sections"])))
    for i, sec in enumerate(review["sections"], 1):
        _tb(s, 0.75, y, 0.7, 0.45, f"{i:02d}", size=16, color=ACCENT2, bold=True, font="Arial")
        _tb(s, 1.5, y, 10.6, 0.45, sec["heading"], size=17, color=INK)
        n_ev = len(sec["evidence"])
        _tb(s, 11.6, y + 0.06, 1.1, 0.35, f"{n_ev} preuve(s)", size=9.5, color=GREY, font="Arial", align=PP_ALIGN.RIGHT)
        y += plan_gap
    _notes(s, "Annoncer le plan : un axe par section thématique, puis méthodes, résultats, lacunes.")

    # --- 4..n. sections
    for sec in review["sections"]:
        s = prs.slides.add_slide(blank)
        _set_bg(s, PAPER)
        _rect(s, 0, 0, 0.22, 7.5, ACCENT if sec["kind"] != "gaps" else ACCENT2, radius=False)
        _tb(s, 0.75, 0.5, 11.5, 0.9, sec["heading"], size=27, bold=True)
        if not sec.get("paragraphs"):
            _tb(s, 0.75, 1.3, 11.4, 0.75, sec["lead"], size=11, color=GREY, italic=True, font="Arial")
        paragraphs = sec.get("paragraphs") or []
        if paragraphs:
            # le corps de la slide est le texte rédigé, pas une liste d'extraits
            shown = paragraphs[0] if len(paragraphs[0]) > 380 else " ".join(paragraphs)[:620]
            _rect(s, 0.78, 2.15, 0.055, 3.9, ACCENT2 if sec["kind"] == "gaps" else ACCENT, radius=False)
            _tb(s, 1.05, 2.12, 10.7, 4.0, _short(shown, 620), size=14, color=INK, spacing=1.28)
            first_pages = [c for ev in sec["evidence"] for c in ev["cites"]][:6]
            if first_pages:
                _tb(s, 1.05, 6.35, 10.7, 0.35,
                    "Sources citées : " + ", ".join(f"[{c}]" for c in first_pages),
                    size=10, color=ACCENT, bold=True, font="Arial")
            y = 2.2
        else:
            y = 2.2
            for ev in sec["evidence"][:4]:
                _rect(s, 0.78, y, 0.055, 0.9, ACCENT2 if sec["kind"] == "gaps" else ACCENT, radius=False)
                _tb(s, 1.05, y, 10.6, 0.95, _short(ev["text"], 240), size=13, color=INK, italic=True, spacing=1.12)
                _tb(s, 11.8, y + 0.62, 1.0, 0.3, ", ".join(f"[{c}]" for c in ev["cites"]), size=10, color=ACCENT, bold=True, font="Arial", align=PP_ALIGN.RIGHT)
                y += 1.18
        note_lines = [f"Extraits verbatim — sources : " + ", ".join(f"[{c}]" for c in ev["cites"]) + f"\n{ev['text']}" for ev in sec["evidence"]]
        _notes(s, sec["heading"] + "\n" + sec["lead"] + "\n\n" + "\n\n".join(paragraphs + ["— Extrais vérifiables —"] + note_lines))

    # --- tableau des thèmes
    s = prs.slides.add_slide(blank)
    _set_bg(s, PAPER)
    _tb(s, 0.75, 0.55, 11, 0.55, "Axes thématiques et force des preuves", size=26, bold=True)
    rows = len(review["themes"]) + 1
    tbl_shape = s.shapes.add_table(rows, 4, PInches(0.75), PInches(1.55), PInches(11.85), PInches(0.5 * rows))
    table = tbl_shape.table
    widths = [6.1, 1.7, 2.0, 2.05]
    for i, w in enumerate(widths):
        table.columns[i].width = PInches(w)
    for i, h in enumerate(["Axe", "Articles", "Années", "Cit. moyen"]):
        cell = table.cell(0, i)
        cell.text = h
        for p in cell.text_frame.paragraphs:
            for r in p.runs:
                r.font.size = PPt(11)
                r.font.bold = True
                r.font.name = "Arial"
                r.font.color.rgb = PRGB.from_string(PAPER)
        cell.fill.solid()
        cell.fill.fore_color.rgb = PRGB.from_string(INK)
    for ri, th in enumerate(review["themes"], 1):
        vals = [th["label"], str(th["size"]), f"{th['year_min'] or '—'}–{th['year_max'] or '—'}", str(th["mean_citations"])]
        for ci, v in enumerate(vals):
            cell = table.cell(ri, ci)
            cell.text = v
            for p in cell.text_frame.paragraphs:
                for r in p.runs:
                    r.font.size = PPt(10.5)
                    r.font.name = "Arial"
            cell.fill.solid()
            cell.fill.fore_color.rgb = PRGB.from_string("FFFFFF" if ri % 2 else "F2EEE7")
    _notes(s, "Tableau généré automatiquement à partir des métadonnées (volume, années, citations moyennes). Sert à argumenter la maturité de chaque axe.")

    # --- sources principales
    s = prs.slides.add_slide(blank)
    _set_bg(s, INK)
    _tb(s, 0.75, 0.5, 11, 0.5, "Sources principales", size=24, bold=True, color=PAPER)
    y = 1.3
    for src in review.get("top_sources", [])[:8]:
        _tb(s, 0.75, y, 0.6, 0.3, f"[{src['n']}]", size=10, color="9FD3C0", bold=True, font="Arial")
        _tb(s, 1.35, y, 8.4, 0.55, _short(src["title"], 105), size=12, color=PAPER)
        _tb(s, 9.9, y, 2.9, 0.3, f"{_short(src.get('venue') or src['source_db'], 38)} · {src.get('year') or 's.d.'}", size=9, color="8E887C", font="Arial", align=PP_ALIGN.RIGHT)
        y += 0.68
    _notes(s, "Sources citées dans la revue, triées par score composite (pertinence, citations, récence).")

    # --- traçabilité
    s = prs.slides.add_slide(blank)
    _set_bg(s, PAPER)
    _tb(s, 0.75, 0.6, 11.4, 0.7, "Traçabilité & relecture humaine", size=26, bold=True)
    y = 1.7
    for note in review.get("notes", []):
        _rect(s, 0.78, y + 0.08, 0.06, 0.28, ACCENT, radius=False)
        _tb(s, 1.05, y, 11.0, 0.6, note, size=12.5, color=INK)
        y += 0.95
    _tb(s, 0.78, y + 0.35, 11.4, 0.6,
        "Scholia · espace de travail de recherche — prototype. Les limites, méthodes et chiffres doivent être revérifiés avant publication.",
        size=9.5, color=GREY, italic=True, font="Arial")

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


# --------------------------------------------------------------------------- #
# autres formats
# --------------------------------------------------------------------------- #
def sources_to_bibtex(sources: list[dict[str, Any]]) -> str:
    entries = []
    for src in sources:
        key = _bib_key(src)
        kind = "misc" if src["source_db"] == "arXiv" else "article"
        lines = [f"@{kind}{{{key},"]
        if src.get("authors"):
            lines.append(f"  author  = {{{' and '.join(src['authors'])}}},")
        lines.append(f"  title   = {{{src['title']}}},")
        if src.get("year"):
            lines.append(f"  year    = {{{src['year']}}},")
        if kind == "article":
            lines.append(f"  journal = {{{src.get('venue') or 'n/a'}}},")
        if src.get("doi"):
            lines.append(f"  doi     = {{{src['doi']}}},")
        if src.get("url"):
            lines.append(f"  url     = {{{src['url']}}},")
        lines.append(f"  note    = {{Indexé via {src['source_db']}; cité {src.get('citations', 0)} fois}},")
        lines.append("}")
        entries.append("\n".join(lines))
    return "\n\n".join(entries) + "\n"


def sources_to_ris(sources: list[dict[str, Any]]) -> str:
    out = []
    for src in sources:
        out.append("TY  - JOUR")
        for a in src.get("authors", []):
            out.append(f"AU  - {a}")
        out.append(f"TI  - {src['title']}")
        if src.get("year"):
            out.append(f"PY  - {src['year']}")
        out.append(f"JO  - {src.get('venue') or ''}")
        if src.get("doi"):
            out.append(f"DO  - {src['doi']}")
        out.append(f"UR  - {src.get('url') or ''}")
        out.append(f"AB  - {src.get('abstract') or ''}")
        out.append("ER  - ")
        out.append("")
    return "\n".join(out)


def sources_to_csv(sources: list[dict[str, Any]]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["n", "title", "authors", "year", "venue", "doi", "url", "citations", "source_db", "score", "abstract"])
    for s in sources:
        writer.writerow([
            s.get("n", ""), s["title"], "; ".join(s.get("authors", [])), s.get("year", ""),
            s.get("venue", ""), s.get("doi", ""), s.get("url", ""), s.get("citations", 0),
            s.get("source_db", ""), s.get("score", ""), s.get("abstract", ""),
        ])
    return buf.getvalue().encode("utf-8-sig")


def review_to_markdown(review: dict[str, Any]) -> str:
    st = review["stats"]
    lines = [
        f"# {review['title']}",
        "",
        f"*Généré le {_today()} · {st['n_sources']} sources · {st['year_min']}–{st['year_max']} · "
        f"{st['n_themes']} axes · bases : {', '.join(st['databases'])}*",
        "",
        "> Revue rédigée : les paragraphes sont écrits par Scholia à partir du corpus ; chaque énoncé "
        "propositionnel porte le numéro de sa notice et les extraits verbatim sont fournis sous chaque section.",
        "",
    ]
    for sec in review["sections"]:
        lines += [f"## {sec['heading']}", ""]
        if not sec.get("paragraphs"):
            lines += [f"*{sec['lead']}*", ""]
        for para in sec.get("paragraphs", []):
            lines += [para, ""]
        if sec.get("paragraphs") and sec["evidence"]:
            lines += ["**Preuves verbatim**", ""]
        for ev in sec["evidence"]:
            cites = ", ".join(f"[{c}]" for c in ev["cites"])
            lines.append(f"- « {ev['text']} » {cites}")
        lines.append("")
    lines += ["## Axes thématiques", "", "| Axe | Articles | Années | Cit. moy. |", "|---|---|---|---|"]
    for th in review["themes"]:
        lines.append(f"| {th['label']} | {th['size']} | {th['year_min']}–{th['year_max']} | {th['mean_citations']} |")
    lines += ["", "## Références", ""]
    for src in review["sources"]:
        doi = f" https://doi.org/{src['doi']}" if src.get("doi") else f" {src.get('url','')}"
        lines.append(f"[{src['n']}] {', '.join(src['authors'][:3])} ({src.get('year') or 's. d.'}). {src['title']}. {src.get('venue','')}.{doi}")
    return "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- #
# Documents (PDF)
# --------------------------------------------------------------------------- #
def document_review_to_docx(review: dict[str, Any], meta: dict[str, Any]) -> bytes:
    doc = Document()
    style = doc.styles["Normal"]
    style.font.name = "Calibri"
    style.font.size = Pt(11)
    style.paragraph_format.space_after = Pt(7)
    for section in doc.sections:
        section.left_margin = section.right_margin = Inches(1.05)

    header = doc.add_paragraph()
    hr = header.add_run("SCHOLIA · LECTURE DE PDF")
    hr.font.size = Pt(9)
    hr.bold = True
    hr.font.color.rgb = RGBColor.from_string(ACCENT)

    title = doc.add_paragraph()
    tr = title.add_run(review["title"])
    tr.font.size = Pt(22)
    tr.bold = True
    tr.font.color.rgb = RGBColor.from_string(INK)

    sub = doc.add_paragraph()
    st = review["stats"]
    sr = sub.add_run(
        f"{meta.get('filename', '')} · {st['pages']} pages · {st['words']} mots · "
        f"{st['images']} images · {st['sections']} sections · {st['references']} références"
    )
    sr.font.size = Pt(9.5)
    sr.font.color.rgb = RGBColor.from_string(GREY)

    if meta.get("authors"):
        a = doc.add_paragraph()
        ar = a.add_run(meta["authors"][:300])
        ar.font.size = Pt(9.5)
        ar.italic = True
        ar.font.color.rgb = RGBColor.from_string(GREY)

    for note in review.get("notes", []):
        p = doc.add_paragraph()
        nr = p.add_run("• " + note)
        nr.font.size = Pt(9)
        nr.italic = True
        nr.font.color.rgb = RGBColor.from_string(GREY)

    for sec in review["sections"]:
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(14)
        hr = h.add_run(sec["heading"])
        hr.bold = True
        hr.font.size = Pt(14)
        hr.font.color.rgb = RGBColor.from_string(INK)

        lead = doc.add_paragraph()
        lr = lead.add_run(sec["lead"])
        lr.font.size = Pt(10)
        lr.font.color.rgb = RGBColor.from_string(GREY)

        for ev in sec["evidence"]:
            p = doc.add_paragraph(style="List Bullet")
            q = p.add_run(f"« {ev['text']} »")
            q.font.size = Pt(10.5)
            pages = ", ".join(f"p. {x}" for x in ev.get("pages", []))
            c = p.add_run("  " + pages)
            c.font.size = Pt(9)
            c.bold = True
            c.font.color.rgb = RGBColor.from_string(ACCENT)

    h = doc.add_paragraph()
    h.paragraph_format.space_before = Pt(18)
    hr = h.add_run("Structure détectée")
    hr.bold = True
    hr.font.size = Pt(13)

    table = doc.add_table(rows=1, cols=3)
    table.style = "Light Grid Accent 1"
    for i, label in enumerate(["Section", "Pages", "Mots"]):
        cell = table.rows[0].cells[i]
        cell.text = label
        for p in cell.paragraphs:
            for run in p.runs:
                run.font.size = Pt(9)
                run.bold = True
    for item in review.get("structure", []):
        row = table.add_row().cells
        values = [item["heading"], f"{item['page_start']}–{item['page_end']}", str(item["words"])]
        for i, v in enumerate(values):
            row[i].text = v
            for p in row[i].paragraphs:
                for run in p.runs:
                    run.font.size = Pt(9)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def document_review_to_markdown(review: dict[str, Any], meta: dict[str, Any]) -> str:
    st = review["stats"]
    lines = [
        f"# {review['title']}",
        "",
        f"*{meta.get('filename', '')} · {st['pages']} pages · {st['words']} mots · "
        f"{st['sections']} sections · {st['references']} références*",
        "",
    ]
    if meta.get("authors"):
        lines += [f"**{meta['authors'][:300]}**", ""]
    for note in review.get("notes", []):
        lines.append(f"> {note}")
    lines.append("")
    for sec in review["sections"]:
        lines += [f"## {sec['heading']}", ""]
        if not sec.get("paragraphs"):
            lines += [f"*{sec['lead']}*", ""]
        for ev in sec["evidence"]:
            pages = ", ".join(f"p. {x}" for x in ev.get("pages", []))
            lines.append(f"- « {ev['text']} » — {pages}")
        lines.append("")
    lines += ["## Structure détectée", "", "| Section | Pages | Mots |", "|---|---|---|"]
    for item in review.get("structure", []):
        lines.append(f"| {item['heading']} | {item['page_start']}–{item['page_end']} | {item['words']} |")
    return "\n".join(lines) + "\n"
