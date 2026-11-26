"""Génération d'une trame de projet de financement ancrée dans le corpus."""
from __future__ import annotations

import io
from datetime import datetime
from typing import Any

from docx import Document
from docx.shared import Inches, Pt, RGBColor

INK = "17150F"
ACCENT = "2E5D4F"
GREY = "6B6660"


def build_proposal(query: str, review: dict[str, Any]) -> dict[str, Any]:
    st = review["stats"]
    themes = review["themes"]
    gaps_sec = next((s for s in review["sections"] if s["kind"] == "gaps"), {"evidence": []})
    methods_sec = next((s for s in review["sections"] if s["kind"] == "methods"), {"evidence": []})
    results_sec = next((s for s in review["sections"] if s["kind"] == "results"), {"evidence": []})

    theme_names = [t["label"] for t in themes]
    joined = ", ".join(theme_names[:-1]) + (" et " + theme_names[-1] if len(theme_names) > 1 else "")

    sections: list[dict[str, Any]] = []

    sections.append({
        "heading": "Résumé exécutif",
        "kind": "text",
        "paragraphs": [
            f"Ce projet porte sur {query}. Une revue de {st['n_sources']} travaux indexés "
            f"({st['year_min']}–{st['year_max']}) montre que le domaine s'organise autour de {st['n_themes']} axes : {joined}. "
            f"Le présent projet vise à combler les verrous identifiés dans cette littérature en combinant "
            f"un protocole expérimental explicite et des indicateurs de réussite mesurables.",
            "Trame générée automatiquement à partir du corpus : à compléter par le porteur de projet "
            "(budget, calendrier, consortium, lettres d'engagement).",
        ],
    })

    sections.append({
        "heading": "État de l'art et verrou scientifique",
        "kind": "evidence",
        "paragraphs": [
            f"Le corpus retenu couvre {st['n_sources']} publications et {st['total_citations']} citations cumulées ; "
            f"les axes {joined} concentrent l'essentiel des contributions."
        ],
        "evidence": (gaps_sec.get("evidence") or [])[:2],
    })

    bullets = [
        f"Objectif {i} — Cartographier et consolider l'axe « {t['label']} » ({t['size']} travaux de référence)."
        for i, t in enumerate(themes[:3], 1)
    ]
    bullets.append(
        "Objectif complémentaire — Produire un jeu de données et un code d'analyse réutilisables, ouverts à la communauté."
    )
    sections.append({
        "heading": "Objectifs",
        "kind": "bullets",
        "bullets": bullets,
    })

    sections.append({
        "heading": "Approche méthodologique",
        "kind": "evidence_bullets",
        "paragraphs": [
            "Les protocoles ci-dessous, extraits verbatim des travaux de référence, servent de base à la conception méthodologique."
        ],
        "evidence": (methods_sec.get("evidence") or [])[:4],
    })

    sections.append({
        "heading": "Résultats attendus et indicateurs",
        "kind": "bullets",
        "bullets": [
            "Deux à trois publications à comité de lecture dans des revues du domaine.",
            "Un artefact ouvert (données + code + rapport de reproductibilité).",
            f"Une revue systématique actualisée couvrant les {st['n_sources']} sources de référence.",
        ],
        "evidence": (results_sec.get("evidence") or [])[:2],
    })

    sections.append({
        "heading": "Risques et mitigation",
        "kind": "evidence_bullets",
        "paragraphs": ["Les limites déclarées par la littérature existante structurent l'analyse de risque."],
        "evidence": (gaps_sec.get("evidence") or [])[:2],
    })

    return {
        "kind": "proposal",
        "title": f"Projet de financement — {query}",
        "query": query,
        "sections": sections,
        "sources": review["sources"],
        "notes": [
            "Trame de rédaction ancrée sur le corpus, sans contenu inventé sur les résultats à venir.",
            "Budget, calendrier et consortium restent à définir par le porteur de projet.",
        ],
    }


def proposal_to_docx(proposal: dict[str, Any]) -> bytes:
    doc = Document()
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(11)
    for section in doc.sections:
        section.left_margin = section.right_margin = Inches(1.05)

    p = doc.add_paragraph()
    r = p.add_run("SCHOLIA · TRAME DE PROJET")
    r.font.size = Pt(9)
    r.bold = True
    r.font.color.rgb = RGBColor.from_string(ACCENT)

    p = doc.add_paragraph()
    r = p.add_run(proposal["title"])
    r.font.size = Pt(22)
    r.bold = True
    r.font.color.rgb = RGBColor.from_string(INK)

    p = doc.add_paragraph()
    r = p.add_run(f"Généré le {datetime.now().strftime('%d/%m/%Y')} · {len(proposal['sources'])} références mobilisées")
    r.font.size = Pt(9.5)
    r.font.color.rgb = RGBColor.from_string(GREY)

    for sec in proposal["sections"]:
        h = doc.add_paragraph()
        h.paragraph_format.space_before = Pt(14)
        hr = h.add_run(sec["heading"])
        hr.bold = True
        hr.font.size = Pt(14)
        hr.font.color.rgb = RGBColor.from_string(INK)

        for para in sec.get("paragraphs", []):
            doc.add_paragraph(para)
        for bullet in sec.get("bullets", []):
            doc.add_paragraph(bullet, style="List Bullet")
        for ev in sec.get("evidence", []):
            para = doc.add_paragraph(style="List Bullet")
            q = para.add_run(f"« {ev['text']} »")
            q.italic = True
            q.font.size = Pt(10)
            c = para.add_run("  " + ", ".join(f"[{x}]" for x in ev["cites"]))
            c.font.size = Pt(9)
            c.bold = True
            c.font.color.rgb = RGBColor.from_string(ACCENT)

    h = doc.add_paragraph()
    h.paragraph_format.space_before = Pt(16)
    hr = h.add_run("Références")
    hr.bold = True
    hr.font.size = Pt(13)

    for src in proposal["sources"]:
        para = doc.add_paragraph()
        para.paragraph_format.left_indent = Inches(0.35)
        para.paragraph_format.first_line_indent = Inches(-0.35)
        run = para.add_run(
            f"[{src['n']}] {', '.join(src['authors'][:3])}"
            f"{' et al.' if len(src['authors']) > 3 else ''} ({src.get('year') or 's. d.'}). "
            f"{src['title']}. {src.get('venue') or ''}. "
        )
        run.font.size = Pt(9.5)
        if src.get("doi"):
            d = para.add_run(f"https://doi.org/{src['doi']}")
            d.font.size = Pt(9)
            d.font.color.rgb = RGBColor.from_string(ACCENT)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
