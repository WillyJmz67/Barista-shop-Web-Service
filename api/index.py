"""Entry-point para Vercel Serverless (Python / Flask).

Vercel importa este módulo y expone `app` (WSGI).
Incluye middleware `VercelPathFix` que restaura `PATH_INFO` desde `__path`
cuando Vercel reescribe rutas dinámicas hacia `/api/index`.
"""
import os
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("VERCEL", "1")

import app as _app_module  # noqa: E402
from app import app  # noqa: E402

app.template_folder = str(ROOT / "templates")
_app_module.PUBLIC_DIR = ROOT / "public"
_app_module.DATA_DIR = ROOT / "data"


class VercelPathFix:
    """Restaura la ruta solicitada originalmente cuando Vercel enruta hacia /api/index."""

    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        qs = environ.get("QUERY_STRING", "")
        extracted_path = None
        if "__path=" in qs:
            pairs = parse_qsl(qs, keep_blank_values=True)
            remaining = []
            for k, v in pairs:
                if k == "__path" and extracted_path is None:
                    extracted_path = v
                else:
                    remaining.append((k, v))
            environ["QUERY_STRING"] = urlencode(remaining, doseq=True)

        path = environ.get("PATH_INFO", "")
        if extracted_path is not None:
            clean = extracted_path if extracted_path.startswith("/") else "/" + extracted_path
            while "//" in clean:
                clean = clean.replace("//", "/")
            environ["PATH_INFO"] = clean
        elif not path or path in ("/api/index", "/api/index.py", "api/index", "api/index.py"):
            for key in (
                "HTTP_X_VERCEL_ORIGINAL_PATH",
                "HTTP_X_ORIGINAL_URL",
                "HTTP_X_REWRITE_URL",
                "REQUEST_URI",
                "RAW_URI",
            ):
                raw = environ.get(key, "")
                if raw and not raw.startswith("/api/index"):
                    clean = raw.split("?", 1)[0]
                    environ["PATH_INFO"] = clean if clean.startswith("/") else "/" + clean
                    break
            else:
                environ["PATH_INFO"] = "/"
        elif not path.startswith("/"):
            environ["PATH_INFO"] = "/" + path

        return self.wsgi_app(environ, start_response)


app.wsgi_app = VercelPathFix(app.wsgi_app)

__all__ = ["app"]
