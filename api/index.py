"""Point d'entrée serverless Vercel.

Vercel route toutes les requêtes vers ce fichier (voir vercel.json). Le middleware
ci-dessous rétablit le chemin d'origine lorsque le runtime réécrit l'URL en
`/api/index`, afin que le routeur FastAPI fonctionne à l'identique.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.main import app as fastapi_app  # noqa: E402


class PathRestorer:
    """ASGI middleware : /api/index/... -> /..."""

    def __init__(self, asgi_app):
        self.asgi_app = asgi_app

    async def __call__(self, scope, receive, send):
        if scope.get("type") == "http":
            path = scope.get("path", "/")
            for prefix in ("/api/index.py", "/api/index"):
                if path == prefix or path.startswith(prefix + "/"):
                    rest = path[len(prefix):] or "/"
                    scope = dict(scope)
                    scope["path"] = rest
                    scope["raw_path"] = rest.encode()
                    break
        await self.asgi_app(scope, receive, send)


app = PathRestorer(fastapi_app)
handler = app  # alias pour certains runtimes
