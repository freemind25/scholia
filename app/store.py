"""Résolution des répertoires de stockage (local, Docker, serverless).

Sur Vercel (ou tout système de fichiers en lecture seule), les données vont dans
le répertoire temporaire. Le stockage est éphémère : c'est documenté dans le README.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
_FALLBACK = Path(tempfile.gettempdir()) / "scholia"


def _resolve(env_key: str, sub: str) -> Path:
    override = os.environ.get(env_key)
    if override:
        candidates = [Path(override)]
    elif os.environ.get("VERCEL") or os.environ.get("AWS_LAMBDA_FUNCTION_NAME"):
        candidates = [_FALLBACK / sub]
    else:
        candidates = [BASE_DIR / "data" / sub]

    for path in candidates:
        try:
            path.mkdir(parents=True, exist_ok=True)
            probe = path / ".write-probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return path
        except OSError:
            continue

    fallback = _FALLBACK / sub
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback


RUNS_DIR = _resolve("SCHOLIA_RUNS_DIR", "runs")
DOCS_DIR = _resolve("SCHOLIA_DOCS_DIR", "documents")
EPHEMERAL = RUNS_DIR != (BASE_DIR / "data" / "runs")
