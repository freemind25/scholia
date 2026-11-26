"""Tests de la rédaction (app/synth.py) : la revue doit être écrite, pas recopiée."""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import exports  # noqa: E402
from tests.test_modes import _review  # noqa: E402


def test_every_section_is_written():
    rev = _review()
    kinds = {s["kind"] for s in rev["sections"]}
    assert {"intro", "theme", "methods", "results", "gaps", "synthesis"} <= kinds
    for sec in rev["sections"]:
        paragraphs = sec.get("paragraphs") or []
        assert paragraphs, f"section sans rédaction : {sec['heading']}"
        assert all(len(p.split()) >= 12 for p in paragraphs), sec["heading"]


def test_prose_dominates_verbatim():
    rev = _review()
    assert rev["stats"]["prose_words"] > rev["stats"]["quoted_words"]
    assert rev["stats"]["prose_share"] >= 0.5


def test_citations_are_existing_notices():
    rev = _review()
    valid = {int(s["n"]) for s in rev["sources"]}
    cited = set()
    for sec in rev["sections"]:
        for para in sec.get("paragraphs", []):
            for group in re.findall(r"\[(\d+(?:,\s*\d+)*)\]", para):
                cited |= {int(x) for x in group.split(",")}
    assert cited, "aucune citation dans le texte rédigé"
    assert cited <= valid, f"citations hors corpus : {cited - valid}"


def test_paragraphs_are_sentences_not_bullets():
    rev = _review()
    for sec in rev["sections"]:
        for para in sec.get("paragraphs", []):
            assert not para.lstrip().startswith(("-", "•", "«")), para[:80]
            assert para.count(".") >= 2, f"paragraphe trop court : {para[:80]}"


def test_exports_carry_prose():
    rev = _review()
    md = exports.review_to_markdown(rev)
    first = rev["sections"][1]["paragraphs"][0][:60]
    assert first in md
    assert "**Preuves verbatim**" in md
    docx = exports.review_to_docx(rev)
    assert docx[:4] == b"PK\x03\x04"
    assert len(docx) > 20000
    pptx = exports.review_to_pptx(rev)
    assert pptx[:4] == b"PK\x03\x04"
