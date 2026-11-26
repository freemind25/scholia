"""Point d'entrée serverless Vercel.

Vercel route toutes les requêtes vers ce fichier (voir vercel.json). Le runtime
n'accepte comme ASGI que des instances Starlette/FastAPI : on exporte donc
directement l'application et on rétablit le chemin d'origine via un middleware
HTTP (placé avant le routeur), car la réécriture Vercel remplace l'URL par
`/api/index`.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import app  # noqa: E402  (instance FastAPI — ASGI)

_PREFIXES = ("/api/index.py", "/api/index")


@app.middleware("http")
async def restore_original_path(request, call_next):
    path = request.scope.get("path", "/")
    for prefix in _PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            rest = path[len(prefix):] or "/"
            request.scope["path"] = rest
            request.scope["raw_path"] = rest.encode()
            break
    return await call_next(request)


handler = app  # alias pour les runtimes qui cherchent `handler`
