"""Socle des modes « rapport » : payload commun + exports markdown / docx.

Un rapport est un dictionnaire :
    {title, lead, sections: [{heading, paragraphs, bullets, evidence}],
     extras: {kind, ...}, references: [...]}

Les extras peuvent contenir `tables: [{heading, columns, rows}]`, rendues par les
deux exporteurs ci-dessous : les modes ajoutés n'ont donc qu'à décrire leurs
données, jamais leur mise en page.
"""
from __future__ import annotations

import io
from datetime import datetime, timezone
from typing import Any

from docx import Document
from docx.shared import Inches, Pt, RGBColor

INK = "17150F"
ACCENT = "2E5D4F"
GREY = "6B6660"


def _cites(ev: dict[str, Any]) -> str:
    bits = []
    if ev.get("cites"):
        bits.append("[" + ", ".join(str(c) for c in ev["cites"]) + "]")
    if ev.get("pages"):
        bits.append("p. " + ", ".join(str(p) for p in ev["pages"]))
    return " ".join(bits)


def report_to_markdown(report: dict[str, Any], meta: dict[str, Any] | None = None) -> str:
    meta = meta or {}
    lines: list[str] = [f"# {report.get('title', 'Rapport')}", ""]
    if meta.get("mode_label"):
        lines += [f"*{meta['mode_label']} — Scholia, {datetime.now(timezone.utc):%d/%m/%Y}*", ""]
    if report.get("lead"):
        lines += [report["lead"], ""]

    for sec in report.get("sections", []):
        lines += [f"## {sec['heading']}", ""]
        for para in sec.get("paragraphs", []):
            lines += [para, ""]
        for bullet in sec.get("bullets", []):
            lines.append(f"- {bullet}")
        if sec.get("bullets"):
            lines.append("")
        for ev in sec.get("evidence", []):
            lines += [f"> « {ev.get('text', '').strip()} » {_cites(ev)}".rstrip(), ""]

    extras = report.get("extras") or {}
    for table in extras.get("tables", []) or []:
        lines += [f"### {table['heading']}", ""]
        cols = table["columns"]
        lines.append("| " + " | ".join(str(c) for c in cols) + " |")
        lines.append("|" + "|".join("---" for _ in cols) + "|")
        for row in table["rows"]:
            lines.append("| " + " | ".join(str(c) for c in row) + " |")
        lines.append("")

    refs = report.get("references") or []
    if refs:
        lines += ["## Références", ""]
        for r in refs:
            authors = ", ".join((r.get("authors") or [])[:3]) or "—"
            lines.append(
                f"[{r['n']}] {authors} ({r.get('year') or 's. d.'}). {r.get('title')}. "
                f"{r.get('venue') or ''} {r.get('doi') or ''}".strip()
            )
    return "\n".join(lines).rstrip() + "\n"


def report_to_docx(report: dict[str, Any], meta: dict[str, Any] | None = None) -> bytes:
    meta = meta or {}
    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(1.0)
        section.bottom_margin = Inches(1.0)
        section.left_margin = Inches(1.05)
        section.right_margin = Inches(1.05)
    style = doc.styles["Normal"]
    style.font.name = "Georgia"
    style.font.size = Pt(11)

    def heading(text: str, size: int = 15, color: RGBColor | None = None, before: int = 16):
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(before)
        p.paragraph_format.space_after = Pt(6)
        run = p.add_run(text)
        run.bold = True
        run.font.size = Pt(size)
        run.font.color.rgb = color or RGBColor.from_string(ACCENT)
        return p

    p = doc.add_paragraph()
    run = p.add_run(report.get("title", "Rapport"))
    run.bold = True
    run.font.size = Pt(21)
    run.font.color.rgb = RGBColor.from_string(INK)

    if meta.get("mode_label"):
        sub = doc.add_paragraph()
        r = sub.add_run(f"{meta['mode_label']} · Scholia · {datetime.now(timezone.utc):%d/%m/%Y}")
        r.italic = True
        r.font.size = Pt(9)
        r.font.color.rgb = RGBColor.from_string(GREY)

    if report.get("lead"):
        lead = doc.add_paragraph(report["lead"])
        lead.runs[0].italic = True

    for sec in report.get("sections", []):
        heading(sec["heading"])
        for para in sec.get("paragraphs", []):
            doc.add_paragraph(para)
        for bullet in sec.get("bullets", []):
            doc.add_paragraph(bullet, style="List Bullet")
        for ev in sec.get("evidence", []):
            quote = doc.add_paragraph()
            quote.paragraph_format.left_indent = Inches(0.3)
            q = quote.add_run(f"« {ev.get('text', '').strip()} » ")
            q.italic = True
            q.font.size = Pt(10)
            tag = quote.add_run(_cites(ev))
            tag.font.size = Pt(8)
            tag.font.color.rgb = RGBColor.from_string(GREY)

    extras = report.get("extras") or {}
    for table in extras.get("tables", []) or []:
        heading(table["heading"], size=12, before=12)
        cols = table["columns"]
        grid = doc.add_table(rows=1, cols=len(cols))
        grid.style = "Light Grid Accent 1"
        for i, name in enumerate(cols):
            cell = grid.rows[0].cells[i]
            cell.text = ""
            run = cell.paragraphs[0].add_run(str(name))
            run.bold = True
            run.font.size = Pt(9)
        for row in table["rows"]:
            cells = grid.add_row().cells
            for i, value in enumerate(row):
                cells[i].text = str(value)
                for par in cells[i].paragraphs:
                    for run in par.runs:
                        run.font.size = Pt(9)

    refs = report.get("references") or []
    if refs:
        heading("Références")
        for r in refs:
            authors = ", ".join((r.get("authors") or [])[:3]) or "—"
            line = (
                f"[{r['n']}] {authors} ({r.get('year') or 's. d.'}). {r.get('title')}. "
                f"{r.get('venue') or ''} {r.get('doi') or ''}"
            ).strip()
            p = doc.add_paragraph(line)
            for run in p.runs:
                run.font.size = Pt(9)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def sources_references(review: dict[str, Any], limit: int | None = None) -> list[dict[str, Any]]:
    srcs = review.get("sources") or []
    return srcs[:limit] if limit else srcs
