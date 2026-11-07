"""Entry-point para Vercel Serverless (Python).

Vercel importa este módulo y sirve la variable `app` (Flask WSGI).
"""
import os
import sys
from pathlib import Path

# Asegura que la raíz del proyecto esté en sys.path para `import app`
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("VERCEL", "1")

import app as _app_module  # noqa: E402
from app import app  # noqa: E402  — instancia Flask

# En Vercel serverless, garantizamos que template_folder y _STATIC_DIRS
# apunten siempre a la raíz real del proyecto empaquetado.
app.template_folder = str(ROOT / "templates")
_app_module._STATIC_DIRS["js"] = str(ROOT / "js")
_app_module._STATIC_DIRS["css"] = str(ROOT / "css")
_app_module._STATIC_DIRS["img"] = str(ROOT / "img")
_app_module._STATIC_DIRS["data"] = str(ROOT / "data")


class VercelPathFix:
    """Garantiza que PATH_INFO conserve la ruta original solicitada cuando
    Vercel redirige todo el tráfico hacia /api/index."""

    def __init__(self, wsgi_app):
        self.wsgi_app = wsgi_app

    def __call__(self, environ, start_response):
        path = environ.get("PATH_INFO", "")
        if not path or path in ("/api/index", "/api/index.py", "api/index", "api/index.py"):
            for key in (
                "HTTP_X_ORIGINAL_URL",
                "HTTP_X_REWRITE_URL",
                "REQUEST_URI",
                "RAW_URI",
            ):
                raw = environ.get(key, "")
                if raw and not raw.startswith("/api/index"):
                    clean_path = raw.split("?", 1)[0]
                    if not clean_path.startswith("/"):
                        clean_path = "/" + clean_path
                    environ["PATH_INFO"] = clean_path
                    break
            else:
                if path in ("/api/index", "/api/index.py"):
                    environ["PATH_INFO"] = "/"
        elif not path.startswith("/"):
            environ["PATH_INFO"] = "/" + path
        return self.wsgi_app(environ, start_response)


app.wsgi_app = VercelPathFix(app.wsgi_app)

__all__ = ["app"]
