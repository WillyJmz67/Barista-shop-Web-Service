import os
import json
import hashlib
import logging
import mercadopago
from urllib.parse import quote, unquote, urlsplit, urlunsplit, parse_qsl, urlencode
from pathlib import Path
from flask import (
    Flask, render_template, request, jsonify,
    send_from_directory, redirect, session, url_for, Response, abort
)
from flask_wtf.csrf import CSRFProtect, CSRFError
from models import db, Product, Order, OrderItem
from supabase_store import (
    SupabaseRestStore,
    get_supabase_rest_credentials,
    extract_project_ref_from_supabase_url,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
PUBLIC_DIR = BASE_DIR / "public"
DATA_DIR = BASE_DIR / "data"

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "templates"),
    static_folder=None,
)
app.url_map.strict_slashes = False

_on_vercel = bool(os.environ.get("VERCEL") or os.environ.get("VERCEL_ENV"))
if _on_vercel:
    app.instance_path = "/tmp"
    try:
        os.makedirs(app.instance_path, exist_ok=True)
    except OSError:
        pass

MP_ACCESS_TOKEN = os.environ.get("MP_ACCESS_TOKEN", "").strip()
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD", "admin123").strip() or "admin123"
WHATSAPP_NUMBER = os.environ.get("WHATSAPP_NUMBER", "573173169936").strip() or "573173169936"
SHOP_NAME = os.environ.get("SHOP_NAME", "Café & Barista").strip() or "Café & Barista"
SHOP_LOCATION = os.environ.get("SHOP_LOCATION", "Villavicencio, Colombia").strip() or "Villavicencio, Colombia"

# Clave secreta determinista en serverless cuando no se define FLASK_SECRET_KEY
_default_secret = os.environ.get("FLASK_SECRET_KEY", "").strip()
if _default_secret:
    app.secret_key = _default_secret
elif _on_vercel:
    seed_material = f"cafe-barista-v2-{ADMIN_PASSWORD}-{WHATSAPP_NUMBER}"
    app.secret_key = hashlib.sha256(seed_material.encode("utf-8")).hexdigest()
else:
    secret_file = BASE_DIR / ".flask_secret"
    try:
        if secret_file.exists():
            app.secret_key = secret_file.read_text().strip()
        else:
            app.secret_key = os.urandom(32).hex()
            secret_file.write_text(app.secret_key)
    except OSError:
        app.secret_key = hashlib.sha256(f"cafe-local-{ADMIN_PASSWORD}".encode()).hexdigest()

app.config["WTF_CSRF_ENABLED"] = True
app.config["WTF_CSRF_TIME_LIMIT"] = None
csrf = CSRFProtect(app)

_INVALID_LIBPQ_PARAMS = {
    "pgbouncer",
    "supa",
    "schema",
    "connection_limit",
    "pool_timeout",
    "statement_cache_size",
    "prepared_statements",
    "sslaccept",
}

_SUPABASE_URL, _SUPABASE_KEY, _SUPABASE_KEY_ENV = get_supabase_rest_credentials()
_SUPABASE_PROJECT_REF = extract_project_ref_from_supabase_url(_SUPABASE_URL)
_REST_STORE = SupabaseRestStore(_SUPABASE_URL, _SUPABASE_KEY) if (_SUPABASE_URL and _SUPABASE_KEY) else None


def _normalize_database_url(url: str) -> str:
    """Normaliza una URI de Postgres/Supabase para SQLAlchemy + psycopg2."""
    if not url:
        return ""

    url = url.strip().strip('"').strip("'")
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)

    if not url.startswith("postgresql"):
        return url

    try:
        scheme, rest = url.split("://", 1)
        if "/" in rest:
            authority, path_part = rest.split("/", 1)
            path_part = "/" + path_part
        elif "?" in rest:
            authority, query_part = rest.split("?", 1)
            path_part = "/postgres?" + query_part
        else:
            authority, path_part = rest, "/postgres"

        if "@" in authority:
            userinfo, hostport = authority.rsplit("@", 1)
            if ":" in userinfo:
                user, raw_pwd = userinfo.split(":", 1)
                user = unquote(user).strip()
                raw_pwd = unquote(raw_pwd).strip()
                # Si el usuario pegó [MI_PASSWORD] conservando los corchetes del template de Supabase
                if len(raw_pwd) > 2 and raw_pwd.startswith("[") and raw_pwd.endswith("]"):
                    raw_pwd = raw_pwd[1:-1]
                # Auto-reparar usuario en Supavisor (*.pooler.supabase.com exige postgres.<project_ref>)
                if "pooler.supabase.com" in hostport.lower() and user == "postgres" and _SUPABASE_PROJECT_REF:
                    user = f"postgres.{_SUPABASE_PROJECT_REF}"
                clean_pwd = quote(raw_pwd, safe="")
                authority = f"{user}:{clean_pwd}@{hostport}"
        rebuilt = f"{scheme}://{authority}{path_part}"
        parts = urlsplit(rebuilt)

        raw_params = parse_qsl(parts.query, keep_blank_values=True)
        filtered_params = [
            (k, v) for (k, v) in raw_params
            if k.lower() not in _INVALID_LIBPQ_PARAMS and v != ""
        ]
        param_keys = {k.lower() for k, _ in filtered_params}

        host_lower = (parts.hostname or "").lower()
        is_local = host_lower in ("localhost", "127.0.0.1", "::1", "")
        if not is_local and "sslmode" not in param_keys:
            filtered_params.append(("sslmode", "require"))

        clean_query = urlencode(filtered_params)
        return urlunsplit((parts.scheme, parts.netloc, parts.path or "/postgres", clean_query, ""))
    except Exception as e:
        logger.warning(f"No se pudo normalizar URI de base de datos: {e}")
        return url


def _collect_postgres_candidates() -> list[tuple[str, str]]:
    """Devuelve lista ordenada de (env_name, normalized_url) priorizando Pooler IPv4 en Vercel."""
    candidates = []
    seen = set()
    for env_key in (
        "POSTGRES_URL",
        "DATABASE_URL",
        "SUPABASE_DB_URL",
        "POSTGRES_URL_NON_POOLING",
        "POSTGRES_PRISMA_URL",
    ):
        raw = os.environ.get(env_key, "").strip()
        if not raw:
            continue
        norm = _normalize_database_url(raw)
        if norm and norm not in seen:
            seen.add(norm)
            candidates.append((env_key, norm))

    if _on_vercel:
        # En Vercel (solo IPv4), priorizar pooler.supabase.com sobre db.<ref>.supabase.co (solo IPv6)
        candidates.sort(
            key=lambda item: (
                0 if "pooler.supabase.com" in item[1] else (2 if ".supabase.co" in item[1] else 1)
            )
        )
    return candidates


_PG_CANDIDATES = _collect_postgres_candidates()
if _PG_CANDIDATES:
    _ACTIVE_DB_ENV, DATABASE_URL = _PG_CANDIDATES[0]
elif _on_vercel:
    _ACTIVE_DB_ENV, DATABASE_URL = ("EPHEMERAL_SQLITE", "sqlite:////tmp/tienda.db")
else:
    _ACTIVE_DB_ENV, DATABASE_URL = ("LOCAL_SQLITE", "sqlite:///tienda.db")

_IS_SQLITE = DATABASE_URL.startswith("sqlite")

app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URL
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
if _IS_SQLITE:
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}
else:
    from sqlalchemy.pool import NullPool
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "poolclass": NullPool,
        "pool_pre_ping": True,
        "connect_args": {"connect_timeout": 8},
    }

db.init_app(app)

_backend_ready = False
_storage_mode = "uninitialized"  # "supabase_postgres" | "supabase_rest" | "sqlite_local" | "vercel_ephemeral"
_last_db_error = None
_diagnostic_hint = None


def load_fallback_products() -> list[dict]:
    json_path = DATA_DIR / "productos.json"
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"Error leyendo data/productos.json: {e}")
        return []


def _diagnose_connection_issue(err_msg: str) -> str:
    msg = (err_msg or "").lower()
    if "db." in DATABASE_URL.lower() and ".supabase.co" in DATABASE_URL.lower() and _on_vercel:
        return (
            "La URL en DATABASE_URL usa el host directo 'db.<ref>.supabase.co' (solo IPv6), "
            "que Vercel no soporta. En Supabase haz clic en 'Connect' y copia la URL del "
            "Transaction/Session Pooler ('aws-0-...pooler.supabase.com:6543') o configura "
            "SUPABASE_URL y SUPABASE_SERVICE_ROLE_KEY en Vercel."
        )
    if "tenant or user not found" in msg:
        return (
            "Supabase Pooler rechazó el usuario ('Tenant or user not found'). Asegúrate de que "
            "el usuario en DATABASE_URL incluya el ID de tu proyecto: 'postgres.TU_PROJECT_REF'."
        )
    if "password authentication failed" in msg:
        return "Contraseña incorrecta en DATABASE_URL. Verifica el Database Password de tu proyecto en Supabase."
    if _on_vercel and not _PG_CANDIDATES and not _REST_STORE:
        return (
            "No se detectó ninguna variable de conexión a Supabase en Vercel. "
            "Agrega DATABASE_URL (Pooler) o SUPABASE_URL + SUPABASE_SERVICE_ROLE_KEY en "
            "Vercel > Settings > Environment Variables y haz Redeploy."
        )
    return f"Detalle de conexión: {err_msg}"


def ensure_backend_ready(force: bool = False) -> str:
    """Inicializa y verifica el motor de almacenamiento activo (Postgres, Supabase REST o SQLite)."""
    global _backend_ready, _storage_mode, _last_db_error, _diagnostic_hint
    if _backend_ready and not force:
        return _storage_mode

    catalog = load_fallback_products()
    catalog_by_slug = {item["slug"]: item for item in catalog if "slug" in item}

    # 1. Intentar PostgreSQL si hay candidatos configurados
    if not _IS_SQLITE:
        try:
            db.session.execute(db.text("SELECT 1"))
            db.create_all()
            existing = Product.query.all()
            if not existing and catalog:
                for item in catalog:
                    db.session.add(Product(
                        nombre=item["nombre"],
                        slug=item["slug"],
                        descripcion=item.get("descripcion", ""),
                        descripcion_corta=item.get("descripcion_corta", ""),
                        precio=int(item["precio"]),
                        imagen=item.get("imagen", ""),
                        categoria=item.get("categoria", "utensilios"),
                        destacado=bool(item.get("destacado", False)),
                        stock=bool(item.get("stock", True)),
                    ))
                db.session.commit()
                logger.info(f"Supabase Postgres inicializado con {len(catalog)} productos.")
            elif existing and catalog_by_slug:
                updated = 0
                for prod in existing:
                    ref = catalog_by_slug.get(prod.slug)
                    if ref and (
                        not prod.imagen
                        or "unsplash.com" in prod.imagen
                    ):
                        prod.imagen = ref["imagen"]
                        updated += 1
                if updated:
                    db.session.commit()

            _storage_mode = "supabase_postgres"
            _last_db_error = None
            _diagnostic_hint = None
            _backend_ready = True
            return _storage_mode
        except Exception as pg_err:
            db.session.rollback()
            _last_db_error = str(pg_err)
            _diagnostic_hint = _diagnose_connection_issue(str(pg_err))
            logger.warning(f"PostgreSQL no disponible ({_ACTIVE_DB_ENV}): {pg_err}")

    # 2. Intentar Supabase HTTPS REST API (PostgREST) si SUPABASE_URL + KEY existen
    if _REST_STORE is not None:
        ok, ping_msg = _REST_STORE.ping()
        if ok:
            try:
                _REST_STORE.seed_if_empty(catalog)
                existing_rest = _REST_STORE.list_products()
                for prod in existing_rest:
                    ref = catalog_by_slug.get(prod.slug)
                    if ref and (
                        not prod.imagen
                        or "unsplash.com" in prod.imagen
                    ):
                        _REST_STORE.update_product(prod.id, {"imagen": ref["imagen"]})
            except Exception as seed_err:
                logger.warning(f"Aviso sincronizando catálogo en Supabase REST: {seed_err}")

            _storage_mode = "supabase_rest"
            _last_db_error = None
            _diagnostic_hint = None
            _backend_ready = True
            return _storage_mode
        else:
            _last_db_error = f"Supabase REST ({_SUPABASE_KEY_ENV}): {ping_msg}"
            _diagnostic_hint = (
                "Se detectó SUPABASE_URL pero la tabla 'products' aún no existe o falta permiso. "
                "Ejecuta supabase/schema.sql en el SQL Editor de Supabase."
            )
            logger.warning(_last_db_error)

    # 3. SQLite local (desarrollo) o SQLite temporal en /tmp (respaldo de emergencia en Vercel)
    try:
        if not _IS_SQLITE:
            # Si falló Postgres en Vercel y tampoco hay REST, servir desde catálogo en memoria/JSON
            _storage_mode = "vercel_ephemeral"
            _backend_ready = True
            return _storage_mode

        db.create_all()
        existing = Product.query.all()
        if not existing and catalog:
            for item in catalog:
                kwargs = dict(
                    nombre=item["nombre"],
                    slug=item["slug"],
                    descripcion=item.get("descripcion", ""),
                    descripcion_corta=item.get("descripcion_corta", ""),
                    precio=int(item["precio"]),
                    imagen=item.get("imagen", ""),
                    categoria=item.get("categoria", "utensilios"),
                    destacado=bool(item.get("destacado", False)),
                    stock=bool(item.get("stock", True)),
                )
                if "id" in item:
                    kwargs["id"] = item["id"]
                db.session.add(Product(**kwargs))
            db.session.commit()
        elif existing and catalog_by_slug:
            updated = 0
            for prod in existing:
                ref = catalog_by_slug.get(prod.slug)
                if ref and (
                    not prod.imagen
                    or "unsplash.com" in prod.imagen
                ):
                    prod.imagen = ref["imagen"]
                    updated += 1
            if updated:
                db.session.commit()

        if _on_vercel:
            _storage_mode = "vercel_ephemeral"
            if not _diagnostic_hint:
                _diagnostic_hint = _diagnose_connection_issue("")
        else:
            _storage_mode = "sqlite_local"
        _backend_ready = True
        return _storage_mode
    except Exception as sq_err:
        db.session.rollback()
        _last_db_error = str(sq_err)
        _storage_mode = "vercel_ephemeral"
        _backend_ready = True
        return _storage_mode


# ─── HELPERS DE ACCESO UNIFICADO A DATOS ─────────────────────────────────────

def store_list_products(featured_only: bool = False) -> list:
    mode = ensure_backend_ready()
    if mode == "supabase_rest" and _REST_STORE:
        return _REST_STORE.list_products(featured_only=featured_only)
    if mode in ("supabase_postgres", "sqlite_local") or (mode == "vercel_ephemeral" and _IS_SQLITE):
        try:
            q = Product.query
            if featured_only:
                q = q.filter_by(destacado=True).order_by(Product.id.asc())
            else:
                q = q.order_by(Product.destacado.desc(), Product.id.asc())
            rows = q.all()
            if rows:
                return rows
        except Exception as e:
            logger.warning(f"Fallo consultando Product en SQLAlchemy: {e}")

    fallback = load_fallback_products()
    if featured_only:
        fallback = [p for p in fallback if p.get("destacado")]
    from supabase_store import ProductRecord
    return [ProductRecord(**p) for p in fallback]


def store_get_product(product_id: int):
    mode = ensure_backend_ready()
    if mode == "supabase_rest" and _REST_STORE:
        return _REST_STORE.get_product(product_id)
    if mode in ("supabase_postgres", "sqlite_local") or (mode == "vercel_ephemeral" and _IS_SQLITE):
        return db.session.get(Product, product_id)
    return None


@app.context_processor
def inject_shop_config():
    shop_config = {
        "WHATSAPP_NUMBER": WHATSAPP_NUMBER,
        "WHATSAPP_MESSAGE": "¡Hola Café & Barista! Quiero asesoría sobre insumos y equipos de café.",
        "SHOP_NAME": SHOP_NAME,
        "SHOP_LOCATION": SHOP_LOCATION,
        "CURRENCY": "COP",
        "FREE_SHIPPING_THRESHOLD": 200000,
        "HAS_MERCADOPAGO": bool(MP_ACCESS_TOKEN),
    }
    return {"shop_config": shop_config}


def require_admin(f):
    from functools import wraps
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("admin_logged_in"):
            return redirect(url_for("admin_login"))
        return f(*args, **kwargs)
    return wrapper


def _format_cop(amount):
    return f"${int(round(float(amount))):,}".replace(",", ".")


def build_whatsapp_url(items, total, shipping=None, order_id=None):
    shipping = shipping or {}
    lines = [
        f"¡Hola {SHOP_NAME}! Quiero confirmar este pedido:",
        "",
    ]
    for item in items:
        qty = int(item.get("cantidad", 1))
        price = float(item.get("precio", 0))
        subtotal = qty * price
        lines.append(f"• {qty}x {item['nombre']} ({_format_cop(price)} c/u) = {_format_cop(subtotal)}")

    lines.append(f"\n*Total del pedido:* {_format_cop(total)} COP")
    if total >= 200000:
        lines.append("*Envío nacional:* GRATIS")

    if shipping.get("name") or shipping.get("city") or shipping.get("address") or shipping.get("phone"):
        lines.append("\n*Datos de entrega:*")
        if shipping.get("name"):
            lines.append(f"- Nombre: {shipping['name']}")
        if shipping.get("phone"):
            lines.append(f"- Teléfono: {shipping['phone']}")
        if shipping.get("city"):
            lines.append(f"- Ciudad: {shipping['city']}")
        if shipping.get("address"):
            lines.append(f"- Dirección: {shipping['address']}")
        if shipping.get("notes"):
            lines.append(f"- Notas: {shipping['notes']}")

    if order_id:
        lines.append(f"\nReferencia de orden: #{order_id}")

    return f"https://wa.me/{WHATSAPP_NUMBER}?text={quote(chr(10).join(lines))}"


def create_order_from_cart(items, shipping=None):
    shipping = shipping or {}
    mode = ensure_backend_ready()

    for item in items:
        qty = int(item.get("cantidad", 1))
        if qty < 1 or qty > 999:
            raise ValueError(f"Cantidad inválida para {item.get('nombre', 'producto')}")
        prod = store_get_product(int(item.get("id", 0) or 0))
        if prod and getattr(prod, "stock", True) is False:
            raise ValueError(f"Producto agotado: {prod.nombre}")

    total = int(sum(int(i["cantidad"]) * float(i["precio"]) for i in items))

    order_payload = {
        "total": total,
        "status": "Pendiente",
        "customer_name": shipping.get("name", ""),
        "customer_email": shipping.get("email", ""),
        "customer_phone": shipping.get("phone", ""),
        "shipping_name": shipping.get("name", ""),
        "shipping_address": shipping.get("address", ""),
        "shipping_city": shipping.get("city", ""),
        "shipping_phone": shipping.get("phone", ""),
        "shipping_notes": shipping.get("notes", ""),
    }
    items_payload = [
        {
            "product_id": int(item.get("id", 0) or 0),
            "product_name": item["nombre"],
            "cantidad": int(item["cantidad"]),
            "precio": int(float(item["precio"])),
        }
        for item in items
    ]

    if mode == "supabase_rest" and _REST_STORE:
        order = _REST_STORE.create_order(order_payload, items_payload)
        return order, total

    if mode in ("supabase_postgres", "sqlite_local") or (mode == "vercel_ephemeral" and _IS_SQLITE):
        order = Order(**order_payload)
        for it in items_payload:
            order.items.append(OrderItem(**it))
        db.session.add(order)
        db.session.commit()
        return order, total

    return None, total


# ─── RUTAS PÚBLICAS ──────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/productos")
@app.route("/productos/")
def productos():
    return render_template("productos.html")


@app.route("/nosotros")
@app.route("/nosotros/")
def nosotros():
    return render_template("nosotros.html")


@app.route("/js/config.js")
def config_js():
    cfg = inject_shop_config()["shop_config"]
    body = f"window.CONFIG = window.CONFIG || {json.dumps(cfg, ensure_ascii=False)};"
    return Response(body, mimetype="application/javascript")


@app.route("/favicon.svg")
def favicon_svg():
    fav = PUBLIC_DIR / "favicon.svg"
    if fav.exists():
        return send_from_directory(str(PUBLIC_DIR), "favicon.svg", mimetype="image/svg+xml")
    abort(404)


@app.route("/api/placeholder/<path:slug>")
@app.route("/img/placeholder/<path:slug>")
def placeholder_svg(slug):
    clean_title = slug.replace(".svg", "").replace("-", " ").title()[:28]
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 600" width="600" height="600">
      <rect width="600" height="600" fill="#efe9df"/>
      <circle cx="300" cy="260" r="105" fill="#e5ddd1"/>
      <path d="M252 225h82v52c0 22.6-18.4 41-41 41s-41-18.4-41-41v-52z" fill="none" stroke="#1e1916" stroke-width="3"/>
      <path d="M334 236h15c11 0 20 9 20 20s-9 20-20 20h-15" fill="none" stroke="#1e1916" stroke-width="3"/>
      <path d="M238 334h110" stroke="#c85a32" stroke-width="3" stroke-linecap="round"/>
      <text x="300" y="420" text-anchor="middle" fill="#1e1916" font-family="Georgia, serif" font-size="23">{clean_title}</text>
      <text x="300" y="452" text-anchor="middle" fill="#7a6e63" font-family="sans-serif" font-size="12" letter-spacing="3">CAFÉ &amp; BARISTA</text>
    </svg>"""
    return Response(svg, mimetype="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


@app.route("/css/<path:filename>")
def css_files(filename):
    return send_from_directory(str(PUBLIC_DIR / "css"), filename)


@app.route("/js/<path:filename>")
def js_files(filename):
    return send_from_directory(str(PUBLIC_DIR / "js"), filename)


@app.route("/img/<path:filename>")
def img_files(filename):
    return send_from_directory(str(PUBLIC_DIR / "img"), filename)


# ─── API PÚBLICA ─────────────────────────────────────────────────────────────

@app.route("/api/health")
def api_health():
    mode = ensure_backend_ready(force=True)
    prods = store_list_products()
    connected_supabase = mode in ("supabase_postgres", "supabase_rest")
    status = {
        "ok": True,
        "storage_mode": mode,
        "db": "up" if (connected_supabase or not _on_vercel) else "ephemeral_fallback",
        "supabase_connected": connected_supabase,
        "products_count": len(prods),
        "env_detected": {
            "DATABASE_URL": bool(os.environ.get("DATABASE_URL")),
            "POSTGRES_URL": bool(os.environ.get("POSTGRES_URL")),
            "SUPABASE_URL": bool(_SUPABASE_URL),
            "SUPABASE_KEY": bool(_SUPABASE_KEY),
            "FLASK_SECRET_KEY": bool(os.environ.get("FLASK_SECRET_KEY")),
        },
    }
    if _diagnostic_hint:
        status["hint"] = _diagnostic_hint
    if _last_db_error:
        status["last_error"] = _last_db_error
    return jsonify(status)


@app.route("/api/productos")
def api_productos():
    prods = store_list_products(featured_only=False)
    return jsonify([p.to_dict() for p in prods])


@app.route("/api/productos/destacados")
def api_productos_destacados():
    prods = store_list_products(featured_only=True)
    return jsonify([p.to_dict() for p in prods])


@app.route("/api/whatsapp-order", methods=["POST"])
def whatsapp_order():
    data = request.get_json(silent=True) or {}
    items = data.get("items", [])
    if not items:
        return jsonify({"error": "El carrito está vacío"}), 400

    shipping = data.get("shipping", {})
    total = int(sum(int(i.get("cantidad", 1)) * float(i.get("precio", 0)) for i in items))
    order_id = None

    try:
        order, total = create_order_from_cart(items, shipping)
        if order:
            order_id = order.id
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error guardando pedido en base de datos (se continúa por WhatsApp): {e}")

    url = build_whatsapp_url(items, total, shipping, order_id)
    return jsonify({"url": url, "order_id": order_id})


@app.route("/api/create_preference", methods=["POST"])
def create_preference():
    data = request.get_json(silent=True) or {}
    items = data.get("items", [])
    shipping = data.get("shipping", {})

    if not items:
        return jsonify({"error": "El carrito está vacío"}), 400

    total = int(sum(int(i.get("cantidad", 1)) * float(i.get("precio", 0)) for i in items))
    order = None
    order_id = None

    try:
        order, total = create_order_from_cart(items, shipping)
        if order:
            order_id = order.id
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error guardando orden para MercadoPago: {e}")

    if not MP_ACCESS_TOKEN:
        return jsonify({
            "fallback": True,
            "url": build_whatsapp_url(items, total, shipping, order_id),
            "order_id": order_id,
        })

    try:
        sdk = mercadopago.SDK(MP_ACCESS_TOKEN)
        preference_items = [
            {
                "title": item["nombre"],
                "quantity": int(item["cantidad"]),
                "unit_price": float(item["precio"]),
                "currency_id": "COP",
            }
            for item in items
        ]

        payer = {}
        if shipping.get("email"):
            payer["email"] = shipping["email"]
        if shipping.get("name"):
            payer["name"] = shipping["name"].split()[0] if shipping["name"].split() else shipping["name"]
        if shipping.get("phone"):
            payer["phone"] = {"number": shipping["phone"]}

        ref_str = str(order_id or "wa")
        preference_data = {
            "items": preference_items,
            "payer": payer if payer else None,
            "back_urls": {
                "success": request.host_url + f"pg/exito?order_id={ref_str}",
                "failure": request.host_url + f"pg/error?order_id={ref_str}",
                "pending": request.host_url + f"pg/pending?order_id={ref_str}",
            },
            "auto_return": "approved",
            "statement_descriptor": "CAFE & BARISTA",
            "external_reference": ref_str,
        }
        preference_data = {k: v for k, v in preference_data.items() if v is not None}

        result = sdk.preference().create(preference_data)
        init_point = result.get("init_point") or result.get("response", {}).get("init_point")
        preference_id = result.get("id") or result.get("response", {}).get("id")

        if order_id and preference_id:
            if _storage_mode == "supabase_rest" and _REST_STORE:
                _REST_STORE.update_order(order_id, {"preference_id": preference_id})
            elif order:
                order.preference_id = preference_id
                db.session.commit()

        return jsonify({"init_point": init_point, "order_id": order_id})
    except Exception as e:
        logger.error(f"Error creando preferencia de MercadoPago: {e}")
        return jsonify({
            "fallback": True,
            "url": build_whatsapp_url(items, total, shipping, order_id),
            "order_id": order_id,
        })


@app.route("/api/mercadopago/webhook", methods=["POST"])
def mercadopago_webhook():
    data = request.get_json(silent=True)
    if data and data.get("type") == "payment":
        payment_id = data.get("data", {}).get("id")
        if payment_id and MP_ACCESS_TOKEN:
            try:
                sdk = mercadopago.SDK(MP_ACCESS_TOKEN)
                payment = sdk.payment().get(payment_id)
                status = payment.get("response", {}).get("status")
                external_ref = payment.get("response", {}).get("external_reference")
                if external_ref and external_ref.isdigit() and status == "approved":
                    oid = int(external_ref)
                    mode = ensure_backend_ready()
                    if mode == "supabase_rest" and _REST_STORE:
                        _REST_STORE.update_order(oid, {"status": "Pagado", "payment_id": str(payment_id)})
                    else:
                        order = db.session.get(Order, oid)
                        if order:
                            order.status = "Pagado"
                            order.payment_id = str(payment_id)
                            db.session.commit()
            except Exception as e:
                logger.error(f"Error procesando webhook MercadoPago: {e}")
    return jsonify({"ok": True})


# ─── PANEL DE ADMINISTRACIÓN ─────────────────────────────────────────────────

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        if request.form.get("password") == ADMIN_PASSWORD:
            session["admin_logged_in"] = True
            return redirect(url_for("admin_dashboard"))
        return render_template("admin/login.html", error="Contraseña incorrecta"), 401
    return render_template("admin/login.html")


@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_logged_in", None)
    return redirect(url_for("admin_login"))


@app.route("/admin")
@app.route("/admin/")
@require_admin
def admin_dashboard():
    mode = ensure_backend_ready()
    total_products = len(store_list_products())
    total_orders = total_revenue = pending_orders = paid_orders = 0
    recent_orders = []

    try:
        if mode == "supabase_rest" and _REST_STORE:
            all_orders = _REST_STORE.list_orders()
            total_orders = len(all_orders)
            total_revenue = sum(o.total for o in all_orders)
            pending_orders = sum(1 for o in all_orders if o.status == "Pendiente")
            paid_orders = sum(1 for o in all_orders if o.status == "Pagado")
            recent_orders = all_orders[:5]
        else:
            total_orders = Order.query.count()
            total_revenue = db.session.query(db.func.sum(Order.total)).scalar() or 0
            pending_orders = Order.query.filter_by(status="Pendiente").count()
            paid_orders = Order.query.filter_by(status="Pagado").count()
            recent_orders = Order.query.order_by(Order.created_at.desc()).limit(5).all()
    except Exception as e:
        logger.error(f"Error consultando métricas de admin: {e}")

    return render_template(
        "admin/dashboard.html",
        total_orders=total_orders,
        total_revenue=total_revenue,
        pending_orders=pending_orders,
        paid_orders=paid_orders,
        recent_orders=recent_orders,
        total_products=total_products,
        storage_mode=mode,
        db_error=_diagnostic_hint or _last_db_error,
    )


@app.route("/admin/productos")
@require_admin
def admin_productos():
    mode = ensure_backend_ready()
    productos_list = store_list_products()
    return render_template(
        "admin/products.html",
        productos=productos_list,
        storage_mode=mode,
        db_error=_diagnostic_hint or _last_db_error,
    )


@app.route("/admin/productos/sincronizar", methods=["POST"])
@require_admin
def admin_productos_sincronizar():
    mode = ensure_backend_ready(force=True)
    catalog = load_fallback_products()
    try:
        if mode == "supabase_rest" and _REST_STORE:
            _REST_STORE.sync_catalog(catalog)
        else:
            db.create_all()
            for item in catalog:
                existing = Product.query.filter_by(slug=item["slug"]).first()
                if existing:
                    existing.nombre = item["nombre"]
                    existing.descripcion = item.get("descripcion", existing.descripcion)
                    existing.descripcion_corta = item.get("descripcion_corta", existing.descripcion_corta)
                    existing.precio = int(item["precio"])
                    existing.imagen = item.get("imagen", existing.imagen)
                    existing.categoria = item.get("categoria", existing.categoria)
                    existing.destacado = bool(item.get("destacado", existing.destacado))
                else:
                    db.session.add(Product(
                        nombre=item["nombre"],
                        slug=item["slug"],
                        descripcion=item.get("descripcion", ""),
                        descripcion_corta=item.get("descripcion_corta", ""),
                        precio=int(item["precio"]),
                        imagen=item.get("imagen", ""),
                        categoria=item.get("categoria", "utensilios"),
                        destacado=bool(item.get("destacado", False)),
                        stock=bool(item.get("stock", True)),
                    ))
            db.session.commit()
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error sincronizando catálogo: {e}")
    return redirect(url_for("admin_productos"))


@app.route("/admin/productos/nuevo", methods=["GET", "POST"])
@require_admin
def admin_producto_nuevo():
    mode = ensure_backend_ready()
    if request.method == "POST":
        payload = {
            "nombre": request.form["nombre"].strip(),
            "slug": request.form["slug"].strip(),
            "descripcion": request.form.get("descripcion", "").strip(),
            "descripcion_corta": request.form.get("descripcion_corta", "").strip(),
            "precio": int(request.form["precio"]),
            "imagen": request.form.get("imagen", "").strip(),
            "categoria": request.form.get("categoria", "utensilios"),
            "destacado": request.form.get("destacado") == "on",
            "stock": request.form.get("stock") == "on",
        }
        if mode == "supabase_rest" and _REST_STORE:
            _REST_STORE.create_product(payload)
        else:
            db.session.add(Product(**payload))
            db.session.commit()
        return redirect(url_for("admin_productos"))
    return render_template("admin/product_form.html", producto=None, storage_mode=mode)


@app.route("/admin/productos/editar/<int:id>", methods=["GET", "POST"])
@require_admin
def admin_producto_editar(id):
    mode = ensure_backend_ready()
    p = store_get_product(id)
    if not p:
        abort(404)

    if request.method == "POST":
        payload = {
            "nombre": request.form["nombre"].strip(),
            "slug": request.form["slug"].strip(),
            "descripcion": request.form.get("descripcion", "").strip(),
            "descripcion_corta": request.form.get("descripcion_corta", "").strip(),
            "precio": int(request.form["precio"]),
            "imagen": request.form.get("imagen", "").strip(),
            "categoria": request.form.get("categoria", "utensilios"),
            "destacado": request.form.get("destacado") == "on",
            "stock": request.form.get("stock") == "on",
        }
        if mode == "supabase_rest" and _REST_STORE:
            _REST_STORE.update_product(id, payload)
        else:
            for k, v in payload.items():
                setattr(p, k, v)
            db.session.commit()
        return redirect(url_for("admin_productos"))
    return render_template("admin/product_form.html", producto=p, storage_mode=mode)


@app.route("/admin/productos/eliminar/<int:id>", methods=["POST"])
@require_admin
def admin_producto_eliminar(id):
    mode = ensure_backend_ready()
    if mode == "supabase_rest" and _REST_STORE:
        _REST_STORE.delete_product(id)
    else:
        p = db.get_or_404(Product, id)
        db.session.delete(p)
        db.session.commit()
    return redirect(url_for("admin_productos"))


@app.route("/admin/pedidos")
@require_admin
def admin_pedidos():
    mode = ensure_backend_ready()
    orders = []
    try:
        if mode == "supabase_rest" and _REST_STORE:
            orders = _REST_STORE.list_orders()
        else:
            orders = Order.query.order_by(Order.created_at.desc()).all()
    except Exception as e:
        logger.error(f"Error cargando pedidos en admin: {e}")
    return render_template(
        "admin/orders.html",
        orders=orders,
        storage_mode=mode,
        db_error=_diagnostic_hint or _last_db_error,
    )


@app.route("/admin/pedidos/<int:id>/estado", methods=["POST"])
@require_admin
def admin_pedido_estado(id):
    mode = ensure_backend_ready()
    new_status = request.form.get("status", "Pendiente")
    if mode == "supabase_rest" and _REST_STORE:
        _REST_STORE.update_order(id, {"status": new_status})
    else:
        order = db.get_or_404(Order, id)
        order.status = new_status
        db.session.commit()
    return redirect(url_for("admin_pedidos"))


# ─── RETORNO DE PAGOS ────────────────────────────────────────────────────────

@app.route("/pg/exito")
def pg_exito():
    order_id = request.args.get("order_id")
    if order_id and order_id.isdigit():
        try:
            oid = int(order_id)
            mode = ensure_backend_ready()
            if mode == "supabase_rest" and _REST_STORE:
                _REST_STORE.update_order(oid, {"status": "Pagado"})
            else:
                order = db.session.get(Order, oid)
                if order:
                    order.status = "Pagado"
                    db.session.commit()
        except Exception as e:
            logger.warning(f"No se pudo marcar orden {order_id} como Pagado: {e}")
    return render_template("exito.html", order_id=order_id)


@app.route("/pg/error")
def pg_error():
    return render_template("error.html", message="El pago no pudo completarse")


@app.route("/pg/pending")
def pg_pending():
    return render_template("pending.html")


# ─── MANEJO DE ERRORES Y TEARDOWN ────────────────────────────────────────────

@app.teardown_appcontext
def shutdown_session(exception=None):
    db.session.remove()


@app.errorhandler(CSRFError)
def handle_csrf_error(e):
    if request.path.startswith("/admin"):
        return render_template("admin/login.html", error="Tu sesión expiró. Ingresa nuevamente."), 400
    return render_template("error.html", message="La sesión del formulario expiró. Recarga la página."), 400


@app.errorhandler(404)
def not_found(e):
    try:
        return render_template("error.html", message="Página no encontrada"), 404
    except Exception:
        return Response("Página no encontrada", status=404, mimetype="text/plain")


@app.errorhandler(500)
def internal_error(e):
    logger.exception(f"500 Internal Server Error: {e}")
    try:
        return render_template("error.html", message="Ocurrió un inconveniente temporal"), 500
    except Exception:
        return Response("Error interno del servidor", status=500, mimetype="text/plain")


csrf.exempt(whatsapp_order)
csrf.exempt(create_preference)
csrf.exempt(mercadopago_webhook)


if __name__ == "__main__":
    with app.app_context():
        ensure_backend_ready()
    port = int(os.environ.get("PORT", 5000))
    app.run(debug=True, host="0.0.0.0", port=port)
