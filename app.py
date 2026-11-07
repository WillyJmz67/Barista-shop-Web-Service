import os
import json
import hashlib
import logging
import mercadopago
from urllib.parse import quote, unquote, urlsplit, urlunsplit, parse_qsl, urlencode
from pathlib import Path
from flask import (
    Flask, render_template, request, jsonify,
    send_from_directory, redirect, session, url_for, Response
)
from flask_wtf.csrf import CSRFProtect, CSRFError
from models import db, Product, Order, OrderItem

# Configurar logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "templates"),
    static_folder=str(BASE_DIR / "static"),
)
app.url_map.strict_slashes = False

# En Vercel serverless /var/task es read-only. Flask-SQLAlchemy intenta crear
# app.instance_path (por defecto /var/task/instance) en init_app().
# Redirigimos a /tmp (writable) para evitar OSError: [Errno 30] Read-only file system.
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

# Secret key:
# En serverless (Vercel), múltiples instancias procesan requests. Si no se define
# FLASK_SECRET_KEY, derivamos una clave determinista en vez de aleatoria para que
# las sesiones de admin y tokens CSRF no fallen entre invocaciones serverless.
_default_secret = os.environ.get("FLASK_SECRET_KEY", "").strip()
if _default_secret:
    app.secret_key = _default_secret
elif _on_vercel:
    seed_material = f"cafe-barista-vercel-{ADMIN_PASSWORD}-{os.environ.get('DATABASE_URL', '')}"
    app.secret_key = hashlib.sha256(seed_material.encode("utf-8")).hexdigest()
else:
    secret_file = BASE_DIR / ".flask_secret"
    try:
        if secret_file.exists():
            app.secret_key = secret_file.read_text().strip()
        else:
            app.secret_key = os.urandom(32).hex()
            secret_file.write_text(app.secret_key)
            try:
                secret_file.chmod(0o600)
            except OSError:
                pass
    except OSError:
        app.secret_key = hashlib.sha256(f"cafe-local-{ADMIN_PASSWORD}".encode()).hexdigest()

# CSRF Protection
app.config["WTF_CSRF_ENABLED"] = True
app.config["WTF_CSRF_TIME_LIMIT"] = None
csrf = CSRFProtect(app)

# Parámetros de Prisma / Supabase que psycopg2 (libpq) rechaza como "invalid URI query parameter"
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


def _get_raw_database_url() -> str:
    """Busca la URL de base de datos en las variables estándar de Vercel y Supabase."""
    for env_key in (
        "DATABASE_URL",
        "POSTGRES_URL",
        "SUPABASE_DB_URL",
        "POSTGRES_PRISMA_URL",
        "POSTGRES_URL_NON_POOLING",
    ):
        val = os.environ.get(env_key, "").strip().strip('"').strip("'")
        if val:
            return val
    if _on_vercel:
        return "sqlite:////tmp/tienda.db"
    return "sqlite:///tienda.db"


def _normalize_database_url(url: str) -> str:
    """Normaliza DATABASE_URL para Supabase / Postgres / SQLite con psycopg2."""
    if not url:
        return "sqlite:////tmp/tienda.db" if _on_vercel else "sqlite:///tienda.db"

    url = url.strip().strip('"').strip("'")
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)

    if not url.startswith("postgresql"):
        return url

    try:
        # Manejar contraseñas con caracteres especiales (@, #, etc.) sin codificar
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
                clean_pwd = quote(unquote(raw_pwd), safe="")
                authority = f"{unquote(user)}:{clean_pwd}@{hostport}"
        else:
            hostport = authority

        rebuilt = f"{scheme}://{authority}{path_part}"
        parts = urlsplit(rebuilt)

        # Filtrar query params incompatibles con psycopg2 / libpq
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
        logger.warning(f"No se pudo normalizar DATABASE_URL de forma avanzada: {e}")
        return url


RAW_DB_URL = _get_raw_database_url()
DATABASE_URL = _normalize_database_url(RAW_DB_URL)
_IS_SQLITE = DATABASE_URL.startswith("sqlite")

app.config["SQLALCHEMY_DATABASE_URI"] = DATABASE_URL
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
if _IS_SQLITE:
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}
else:
    # Supabase Postgres (serverless): NullPool cierra la conexión al terminar el request
    # y evita agotar conexiones en PgBouncer / Supabase Pooler.
    # Nota: NO pasar statement_cache_size a psycopg2 (no es una opción válida de libpq).
    from sqlalchemy.pool import NullPool
    app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {
        "poolclass": NullPool,
        "pool_pre_ping": True,
        "connect_args": {
            "connect_timeout": 10,
        },
    }

db.init_app(app)

_STATIC_DIRS = {
    "js": str(BASE_DIR / "js"),
    "css": str(BASE_DIR / "css"),
    "img": str(BASE_DIR / "img"),
    "data": str(BASE_DIR / "data"),
}

_db_initialized = False
_last_db_error = None


def load_fallback_products():
    """Carga el catálogo base desde data/productos.json."""
    json_path = BASE_DIR / "data" / "productos.json"
    try:
        with open(json_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        logger.error(f"Error leyendo data/productos.json: {e}")
        return []


def ensure_db_initialized(force: bool = False) -> bool:
    """Crea tablas si no existen y hace seed inicial automático si products está vacío."""
    global _db_initialized, _last_db_error
    if _db_initialized and not force:
        return True

    try:
        db.create_all()
        catalog = load_fallback_products()
        catalog_by_slug = {item["slug"]: item for item in catalog if "slug" in item}

        existing_products = Product.query.all()
        if not existing_products and catalog:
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
                if _IS_SQLITE and "id" in item:
                    kwargs["id"] = item["id"]
                db.session.add(Product(**kwargs))
            db.session.commit()
            logger.info(f"Auto-seed completado: {len(catalog)} productos creados.")
        elif existing_products and catalog_by_slug:
            # Reparar imágenes antiguas rotas de Unsplash si coinciden con slugs del catálogo base
            broken_markers = (
                "1565454797838-56c095aab25e",
                "1594633312681-425c7b97ccd1",
                "1558304974-e0a3d9ae08b2",
                "1585997849201-8f47bacca9c3",
                "1598452963314-b09f397a5881",
            )
            updated = 0
            for prod in existing_products:
                ref = catalog_by_slug.get(prod.slug)
                if ref and (not prod.imagen or any(m in (prod.imagen or "") for m in broken_markers)):
                    prod.imagen = ref["imagen"]
                    updated += 1
            if updated:
                db.session.commit()
                logger.info(f"Se actualizaron {updated} imágenes de productos del catálogo base.")

        _db_initialized = True
        _last_db_error = None
        return True
    except Exception as e:
        db.session.rollback()
        _last_db_error = str(e)
        logger.warning(f"No se pudo inicializar/verificar la base de datos: {e}")
        return False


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
    lines = ["¡Hola Café & Barista! ☕✨", "Quiero realizar el siguiente pedido:", ""]
    for item in items:
        qty = int(item.get("cantidad", 1))
        price = float(item.get("precio", 0))
        subtotal = qty * price
        lines.append(
            f"• {qty}x {item['nombre']} ({_format_cop(price)} c/u) = {_format_cop(subtotal)}"
        )
    lines.append(f"\n*Total estimado:* {_format_cop(total)} COP")

    if shipping.get("name") or shipping.get("city") or shipping.get("address"):
        lines.append("\n*Datos de entrega:*")
        if shipping.get("name"):
            lines.append(f"👤 Nombre: {shipping['name']}")
        if shipping.get("phone"):
            lines.append(f"📱 Tel: {shipping['phone']}")
        if shipping.get("city"):
            lines.append(f"📍 Ciudad: {shipping['city']}")
        if shipping.get("address"):
            lines.append(f"🏠 Dirección: {shipping['address']}")
        if shipping.get("notes"):
            lines.append(f"📝 Notas: {shipping['notes']}")
    if order_id:
        lines.append(f"\n🧾 Referencia de pedido: #{order_id}")
    return f"https://wa.me/{WHATSAPP_NUMBER}?text={quote(chr(10).join(lines))}"


def create_order_from_cart(items, shipping=None):
    shipping = shipping or {}
    ensure_db_initialized()

    for item in items:
        if int(item.get("cantidad", 1)) > 999 or int(item.get("cantidad", 1)) < 1:
            raise ValueError(f"Cantidad inválida para {item.get('nombre', 'producto')}")
        try:
            product = db.session.get(Product, item.get("id", 0))
            if product and product.stock is False:
                raise ValueError(f"Producto agotado: {product.nombre}")
        except ValueError:
            raise
        except Exception:
            pass

    total = sum(int(item["cantidad"]) * float(item["precio"]) for item in items)
    order = Order(
        total=int(total),
        status="Pendiente",
        customer_name=shipping.get("name", ""),
        customer_email=shipping.get("email", ""),
        customer_phone=shipping.get("phone", ""),
        shipping_name=shipping.get("name", ""),
        shipping_address=shipping.get("address", ""),
        shipping_city=shipping.get("city", ""),
        shipping_phone=shipping.get("phone", ""),
        shipping_notes=shipping.get("notes", ""),
    )
    for item in items:
        order.items.append(OrderItem(
            product_id=item.get("id", 0),
            product_name=item["nombre"],
            cantidad=int(item["cantidad"]),
            precio=int(float(item["precio"])),
        ))
    db.session.add(order)
    db.session.commit()
    return order, int(total)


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
    config = {
        "WHATSAPP_NUMBER": WHATSAPP_NUMBER,
        "WHATSAPP_MESSAGE": quote("¡Hola Café & Barista! ☕ Quiero asesoría sobre sus productos de café."),
        "SHOP_NAME": os.environ.get("SHOP_NAME", "Café & Barista"),
        "SHOP_LOCATION": os.environ.get("SHOP_LOCATION", "Villavicencio, Colombia"),
        "CURRENCY": "COP",
        "FREE_SHIPPING_THRESHOLD": 200000,
        "HAS_MERCADOPAGO": bool(MP_ACCESS_TOKEN),
    }
    body = f"const CONFIG = {json.dumps(config, ensure_ascii=False)};"
    return Response(body, mimetype="application/javascript")


@app.route("/img/placeholder/<path:slug>")
def placeholder_svg(slug):
    """Genera un SVG editorial de respaldo para que ninguna imagen se vea rota."""
    clean_title = slug.replace(".svg", "").replace("-", " ").title()[:28]
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 600 500" width="600" height="500">
      <defs>
        <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="#231912"/>
          <stop offset="100%" stop-color="#120c08"/>
        </linearGradient>
      </defs>
      <rect width="600" height="500" fill="url(#bg)"/>
      <circle cx="300" cy="215" r="95" fill="none" stroke="#c59b5f" stroke-width="1.5" stroke-opacity="0.35"/>
      <path d="M255 185h75v48c0 20.7-16.8 37.5-37.5 37.5S255 253.7 255 233v-48z" fill="none" stroke="#c59b5f" stroke-width="2.5"/>
      <path d="M330 195h14c10 0 18 8 18 18s-8 18-18 18h-14" fill="none" stroke="#c59b5f" stroke-width="2.5"/>
      <path d="M242 284h102" stroke="#c59b5f" stroke-width="2.5" stroke-linecap="round"/>
      <text x="300" y="365" text-anchor="middle" fill="#f4ede2" font-family="Georgia, serif" font-size="22" letter-spacing="1">{clean_title}</text>
      <text x="300" y="395" text-anchor="middle" fill="#c59b5f" font-family="sans-serif" font-size="11" letter-spacing="4">CAFÉ &amp; BARISTA · ATELIER</text>
    </svg>"""
    return Response(svg, mimetype="image/svg+xml", headers={"Cache-Control": "public, max-age=86400"})


@app.route("/js/<path:filename>")
def js_files(filename):
    return send_from_directory(_STATIC_DIRS["js"], filename)


@app.route("/css/<path:filename>")
def css_files(filename):
    return send_from_directory(_STATIC_DIRS["css"], filename)


@app.route("/img/<path:filename>")
def img_files(filename):
    return send_from_directory(_STATIC_DIRS["img"], filename)


@app.route("/data/<path:filename>")
def data_files(filename):
    return send_from_directory(_STATIC_DIRS["data"], filename)


@app.route("/api/health")
def api_health():
    """Healthcheck detallado para Vercel + Supabase."""
    engine_type = "sqlite" if _IS_SQLITE else "postgresql"
    status = {
        "ok": True,
        "engine": engine_type,
        "db": "unknown",
        "products_count": 0,
        "using_fallback": False,
    }
    try:
        ensure_db_initialized()
        db.session.execute(db.text("SELECT 1"))
        status["db"] = "up"
        status["products_count"] = Product.query.count()
    except Exception as e:
        status["db"] = f"down: {e}"
        status["using_fallback"] = True
        status["products_count"] = len(load_fallback_products())
    return jsonify(status)


@app.route("/api/productos")
def api_productos():
    try:
        if ensure_db_initialized():
            productos = Product.query.order_by(Product.destacado.desc(), Product.id.asc()).all()
            if productos:
                return jsonify([p.to_dict() for p in productos])
    except Exception as e:
        logger.warning(f"/api/productos usando respaldo JSON por error DB: {e}")

    fallback = load_fallback_products()
    return jsonify(fallback)


@app.route("/api/productos/destacados")
def api_productos_destacados():
    try:
        if ensure_db_initialized():
            productos = Product.query.filter_by(destacado=True).order_by(Product.id.asc()).all()
            if productos:
                return jsonify([p.to_dict() for p in productos])
    except Exception as e:
        logger.warning(f"/api/productos/destacados usando respaldo JSON por error DB: {e}")

    fallback = [p for p in load_fallback_products() if p.get("destacado")]
    return jsonify(fallback)


@app.route("/api/whatsapp-order", methods=["POST"])
def whatsapp_order():
    data = request.get_json(silent=True) or {}
    items = data.get("items", [])
    if not items:
        return jsonify({"error": "Carrito vacío"}), 400

    shipping = data.get("shipping", {})
    total = int(sum(int(i.get("cantidad", 1)) * float(i.get("precio", 0)) for i in items))
    order_id = None

    try:
        order, total = create_order_from_cart(items, shipping)
        order_id = order.id
    except ValueError as e:
        logger.warning(f"Validación de pedido por WhatsApp falló: {e}")
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        # Si la BD falla en producción, no bloquear la venta por WhatsApp
        db.session.rollback()
        logger.error(f"Error guardando pedido en DB (se continúa por WhatsApp): {e}")

    url = build_whatsapp_url(items, total, shipping, order_id)
    logger.info(f"WhatsApp order: order_id={order_id}, total={total}, items={len(items)}")
    return jsonify({"url": url, "order_id": order_id})


@app.route("/api/create_preference", methods=["POST"])
def create_preference():
    data = request.get_json(silent=True) or {}
    items = data.get("items", [])
    shipping = data.get("shipping", {})

    if not items:
        return jsonify({"error": "Carrito vacío"}), 400

    total = int(sum(int(i.get("cantidad", 1)) * float(i.get("precio", 0)) for i in items))
    order = None
    order_id = None

    try:
        order, total = create_order_from_cart(items, shipping)
        order_id = order.id
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error creando orden en DB para preferencia: {e}")

    if not MP_ACCESS_TOKEN:
        return jsonify({
            "fallback": True,
            "url": build_whatsapp_url(items, total, shipping, order_id),
            "order_id": order_id,
        })

    try:
        sdk = mercadopago.SDK(MP_ACCESS_TOKEN)
        preference_items = []
        for item in items:
            preference_items.append({
                "title": item["nombre"],
                "quantity": int(item["cantidad"]),
                "unit_price": float(item["precio"]),
                "currency_id": "COP",
            })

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

        if order:
            order.preference_id = preference_id or ""
            db.session.commit()
        logger.info(f"MercadoPago preference created for order {order_id}: {preference_id}")

        return jsonify({"init_point": init_point, "order_id": order_id})

    except Exception as e:
        logger.error(f"Error creating MercadoPago preference for order {order_id}: {e}")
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
                    order = db.session.get(Order, int(external_ref))
                    if order:
                        order.status = "Pagado"
                        order.payment_id = str(payment_id)
                        db.session.commit()
                        logger.info(f"Order {order.id} marked as Pagado via webhook (payment {payment_id})")
            except Exception as e:
                logger.error(f"Error processing MercadoPago webhook: {e}")
    return jsonify({"ok": True})


# ─── ADMIN ──────────────────────────────────────────

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        if request.form.get("password") == ADMIN_PASSWORD:
            session["admin_logged_in"] = True
            logger.info("Admin login successful")
            return redirect(url_for("admin_dashboard"))
        logger.warning("Admin login failed: invalid password")
        return render_template("admin/login.html", error="Contraseña incorrecta"), 401
    return render_template("admin/login.html")


@app.route("/admin/logout")
def admin_logout():
    session.pop("admin_logged_in", None)
    logger.info("Admin logout")
    return redirect(url_for("admin_login"))


@app.route("/admin")
@app.route("/admin/")
@require_admin
def admin_dashboard():
    ensure_db_initialized()
    try:
        total_orders = Order.query.count()
        total_revenue = db.session.query(db.func.sum(Order.total)).scalar() or 0
        pending_orders = Order.query.filter_by(status="Pendiente").count()
        paid_orders = Order.query.filter_by(status="Pagado").count()
        recent_orders = Order.query.order_by(Order.created_at.desc()).limit(5).all()
        total_products = Product.query.count()
        db_ok = True
    except Exception as e:
        logger.error(f"Error consultando dashboard en DB: {e}")
        total_orders = total_revenue = pending_orders = paid_orders = 0
        recent_orders = []
        total_products = len(load_fallback_products())
        db_ok = False

    return render_template(
        "admin/dashboard.html",
        total_orders=total_orders,
        total_revenue=total_revenue,
        pending_orders=pending_orders,
        paid_orders=paid_orders,
        recent_orders=recent_orders,
        total_products=total_products,
        db_ok=db_ok,
        db_error=_last_db_error,
    )


@app.route("/admin/productos")
@require_admin
def admin_productos():
    ensure_db_initialized()
    try:
        productos = Product.query.order_by(Product.id.asc()).all()
    except Exception as e:
        logger.error(f"Error cargando productos en admin: {e}")
        productos = []
    return render_template("admin/products.html", productos=productos, db_error=_last_db_error)


@app.route("/admin/productos/sincronizar", methods=["POST"])
@require_admin
def admin_productos_sincronizar():
    """Sincroniza o restaura el catálogo base de data/productos.json en la BD."""
    try:
        db.create_all()
        catalog = load_fallback_products()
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
        logger.info("Catálogo base sincronizado desde admin.")
    except Exception as e:
        db.session.rollback()
        logger.error(f"Error sincronizando catálogo: {e}")
    return redirect(url_for("admin_productos"))


@app.route("/admin/productos/nuevo", methods=["GET", "POST"])
@require_admin
def admin_producto_nuevo():
    ensure_db_initialized()
    if request.method == "POST":
        p = Product(
            nombre=request.form["nombre"],
            slug=request.form["slug"],
            descripcion=request.form.get("descripcion", ""),
            descripcion_corta=request.form.get("descripcion_corta", ""),
            precio=int(request.form["precio"]),
            imagen=request.form.get("imagen", ""),
            categoria=request.form.get("categoria", "utensilios"),
            destacado=request.form.get("destacado") == "on",
            stock=request.form.get("stock") == "on",
        )
        db.session.add(p)
        db.session.commit()
        logger.info(f"Admin created product: {p.id} - {p.nombre}")
        return redirect(url_for("admin_productos"))
    return render_template("admin/product_form.html", producto=None)


@app.route("/admin/productos/editar/<int:id>", methods=["GET", "POST"])
@require_admin
def admin_producto_editar(id):
    ensure_db_initialized()
    p = db.get_or_404(Product, id)
    if request.method == "POST":
        p.nombre = request.form["nombre"]
        p.slug = request.form["slug"]
        p.descripcion = request.form.get("descripcion", "")
        p.descripcion_corta = request.form.get("descripcion_corta", "")
        p.precio = int(request.form["precio"])
        p.imagen = request.form.get("imagen", "")
        p.categoria = request.form.get("categoria", "utensilios")
        p.destacado = request.form.get("destacado") == "on"
        p.stock = request.form.get("stock") == "on"
        db.session.commit()
        logger.info(f"Admin updated product: {p.id} - {p.nombre}")
        return redirect(url_for("admin_productos"))
    return render_template("admin/product_form.html", producto=p)


@app.route("/admin/productos/eliminar/<int:id>", methods=["POST"])
@require_admin
def admin_producto_eliminar(id):
    ensure_db_initialized()
    p = db.get_or_404(Product, id)
    nombre = p.nombre
    db.session.delete(p)
    db.session.commit()
    logger.info(f"Admin deleted product: {id} - {nombre}")
    return redirect(url_for("admin_productos"))


@app.route("/admin/pedidos")
@require_admin
def admin_pedidos():
    ensure_db_initialized()
    try:
        orders = Order.query.order_by(Order.created_at.desc()).all()
    except Exception as e:
        logger.error(f"Error cargando pedidos en admin: {e}")
        orders = []
    return render_template("admin/orders.html", orders=orders, db_error=_last_db_error)


@app.route("/admin/pedidos/<int:id>/estado", methods=["POST"])
@require_admin
def admin_pedido_estado(id):
    ensure_db_initialized()
    order = db.get_or_404(Order, id)
    order.status = request.form.get("status", order.status)
    db.session.commit()
    logger.info(f"Admin updated order {id} status to {order.status}")
    return redirect(url_for("admin_pedidos"))


# ─── PÁGINAS PÚBLICAS EXTRA ────────────────────────

@app.route("/pg/exito")
def pg_exito():
    order_id = request.args.get("order_id")
    if order_id and order_id.isdigit():
        try:
            ensure_db_initialized()
            order = db.session.get(Order, int(order_id))
            if order:
                order.status = "Pagado"
                db.session.commit()
                logger.info(f"Order {order_id} marked as Pagado via success page")
        except Exception as e:
            logger.warning(f"No se pudo actualizar estado de orden {order_id}: {e}")
    return render_template("exito.html", order_id=order_id)


@app.route("/pg/error")
def pg_error():
    logger.warning("MercadoPago payment error page accessed")
    return render_template("error.html", message="El pago no pudo procesarse")


@app.route("/pg/pending")
def pg_pending():
    logger.info("MercadoPago payment pending page accessed")
    return render_template("pending.html")


# ─── ERROR HANDLERS ───────────────────────────────────

@app.teardown_appcontext
def shutdown_session(exception=None):
    db.session.remove()


@app.errorhandler(CSRFError)
def handle_csrf_error(e):
    logger.warning(f"CSRF error on {request.path}: {e.description}")
    if request.path.startswith("/admin"):
        return render_template("admin/login.html", error="Tu sesión expiró. Por favor ingresa nuevamente."), 400
    return render_template("error.html", message="La sesión del formulario expiró. Recarga la página e intenta de nuevo."), 400


@app.errorhandler(404)
def not_found(e):
    logger.warning(
        "404 Not Found: path=%s full=%s script=%s info=%s uri=%s",
        request.path,
        request.full_path,
        request.environ.get("SCRIPT_NAME", ""),
        request.environ.get("PATH_INFO", ""),
        request.environ.get("REQUEST_URI", ""),
    )
    try:
        return render_template("error.html", message="Página no encontrada"), 404
    except Exception:
        return Response("Página no encontrada", status=404, mimetype="text/plain")


@app.errorhandler(500)
def internal_error(e):
    logger.exception(f"500 Internal Server Error: {e}")
    try:
        return render_template("error.html", message="Error interno del servidor"), 500
    except Exception:
        return Response("Error interno del servidor", status=500, mimetype="text/plain")


# CSRF exemptions for public APIs
csrf.exempt(whatsapp_order)
csrf.exempt(create_preference)
csrf.exempt(mercadopago_webhook)


if __name__ == "__main__":
    with app.app_context():
        ensure_db_initialized()
    port = int(os.environ.get("PORT", 5000))
    app.run(debug=True, host="0.0.0.0", port=port)
