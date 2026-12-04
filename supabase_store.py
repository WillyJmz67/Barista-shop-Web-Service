"""Cliente ligero para Supabase PostgREST (HTTPS IPv4/IPv6).

Permite que la tienda conecte a Supabase en Vercel incluso cuando:
1. El usuario configuró SUPABASE_URL + SUPABASE_KEY / SUPABASE_SERVICE_ROLE_KEY / SUPABASE_ANON_KEY
   en lugar de DATABASE_URL.
2. DATABASE_URL apunta al host directo IPv6 (db.<ref>.supabase.co:5432), el cual no es
   alcanzable desde funciones serverless IPv4 de Vercel.
"""
import os
import logging
from datetime import datetime
from types import SimpleNamespace
import requests

logger = logging.getLogger(__name__)


def get_supabase_rest_credentials():
    """Obtiene (url, key, key_type) desde variables de entorno comunes en Vercel."""
    url = ""
    for k in ("SUPABASE_URL", "NEXT_PUBLIC_SUPABASE_URL"):
        val = os.environ.get(k, "").strip().strip('"').strip("'").rstrip("/")
        if val:
            url = val
            break

    key = ""
    key_type = ""
    for k in (
        "SUPABASE_SERVICE_ROLE_KEY",
        "SUPABASE_SECRET_KEY",
        "SUPABASE_KEY",
        "SUPABASE_ANON_KEY",
        "NEXT_PUBLIC_SUPABASE_ANON_KEY",
    ):
        val = os.environ.get(k, "").strip().strip('"').strip("'")
        if val:
            key = val
            key_type = k
            break

    return url, key, key_type


def extract_project_ref_from_supabase_url(supabase_url: str) -> str:
    """Extrae el project_ref de https://<project_ref>.supabase.co."""
    if not supabase_url:
        return ""
    try:
        host = supabase_url.split("://", 1)[-1].split("/", 1)[0]
        if host.endswith(".supabase.co"):
            return host.split(".")[0]
    except Exception:
        pass
    return ""


def _parse_dt(val):
    if isinstance(val, datetime):
        return val
    if isinstance(val, str) and val:
        try:
            clean = val.replace("Z", "+00:00")
            return datetime.fromisoformat(clean)
        except Exception:
            pass
    return datetime.utcnow()


class ProductRecord(SimpleNamespace):
    def to_dict(self):
        return {
            "id": self.id,
            "nombre": self.nombre,
            "slug": self.slug,
            "descripcion": getattr(self, "descripcion", ""),
            "descripcion_corta": getattr(self, "descripcion_corta", ""),
            "precio": int(self.precio or 0),
            "imagen": getattr(self, "imagen", ""),
            "categoria": getattr(self, "categoria", "utensilios"),
            "destacado": bool(getattr(self, "destacado", False)),
            "stock": bool(getattr(self, "stock", True)),
        }


class OrderItemRecord(SimpleNamespace):
    def to_dict(self):
        return {
            "id": getattr(self, "id", None),
            "product_id": getattr(self, "product_id", 0),
            "product_name": getattr(self, "product_name", ""),
            "cantidad": int(getattr(self, "cantidad", 1)),
            "precio": int(getattr(self, "precio", 0)),
        }


class OrderRecord(SimpleNamespace):
    def to_dict(self):
        return {
            "id": self.id,
            "customer_name": getattr(self, "customer_name", ""),
            "customer_email": getattr(self, "customer_email", ""),
            "customer_phone": getattr(self, "customer_phone", ""),
            "shipping_name": getattr(self, "shipping_name", ""),
            "shipping_address": getattr(self, "shipping_address", ""),
            "shipping_city": getattr(self, "shipping_city", ""),
            "shipping_phone": getattr(self, "shipping_phone", ""),
            "shipping_notes": getattr(self, "shipping_notes", ""),
            "total": int(getattr(self, "total", 0)),
            "status": getattr(self, "status", "Pendiente"),
            "payment_id": getattr(self, "payment_id", ""),
            "preference_id": getattr(self, "preference_id", ""),
            "created_at": self.created_at.isoformat() if getattr(self, "created_at", None) else None,
            "items": [i.to_dict() for i in getattr(self, "items", [])],
        }


class SupabaseRestStore:
    """Adaptador CRUD sobre PostgREST para products, orders y order_items."""

    def __init__(self, base_url: str, api_key: str):
        self.base_url = base_url.rstrip("/") + "/rest/v1"
        self.api_key = api_key
        self.timeout = 8

    def _headers(self, prefer: str = "") -> dict:
        headers = {
            "apikey": self.api_key,
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }
        if prefer:
            headers["Prefer"] = prefer
        return headers

    def ping(self) -> tuple[bool, str]:
        try:
            r = requests.get(
                f"{self.base_url}/products?select=id&limit=1",
                headers=self._headers(),
                timeout=self.timeout,
            )
            if r.status_code < 300:
                return True, "up"
            return False, f"HTTP {r.status_code}: {r.text[:180]}"
        except Exception as e:
            return False, str(e)

    def _to_product(self, row: dict) -> ProductRecord:
        return ProductRecord(
            id=row.get("id"),
            nombre=row.get("nombre", ""),
            slug=row.get("slug", ""),
            descripcion=row.get("descripcion", ""),
            descripcion_corta=row.get("descripcion_corta", ""),
            precio=int(row.get("precio", 0)),
            imagen=row.get("imagen", ""),
            categoria=row.get("categoria", "utensilios"),
            destacado=bool(row.get("destacado", False)),
            stock=bool(row.get("stock", True)),
            created_at=_parse_dt(row.get("created_at")),
        )

    def _to_order(self, row: dict) -> OrderRecord:
        raw_items = row.get("order_items") or []
        items = [
            OrderItemRecord(
                id=it.get("id"),
                order_id=it.get("order_id"),
                product_id=it.get("product_id", 0),
                product_name=it.get("product_name", ""),
                cantidad=int(it.get("cantidad", 1)),
                precio=int(it.get("precio", 0)),
            )
            for it in raw_items
        ]
        return OrderRecord(
            id=row.get("id"),
            customer_name=row.get("customer_name", ""),
            customer_email=row.get("customer_email", ""),
            customer_phone=row.get("customer_phone", ""),
            shipping_name=row.get("shipping_name", ""),
            shipping_address=row.get("shipping_address", ""),
            shipping_city=row.get("shipping_city", ""),
            shipping_phone=row.get("shipping_phone", ""),
            shipping_notes=row.get("shipping_notes", ""),
            total=int(row.get("total", 0)),
            status=row.get("status", "Pendiente"),
            payment_id=row.get("payment_id", ""),
            preference_id=row.get("preference_id", ""),
            created_at=_parse_dt(row.get("created_at")),
            items=items,
        )

    def list_products(self, featured_only: bool = False) -> list[ProductRecord]:
        query = "select=*&order=destacado.desc,id.asc"
        if featured_only:
            query = "select=*&destacado=eq.true&order=id.asc"
        r = requests.get(
            f"{self.base_url}/products?{query}",
            headers=self._headers(),
            timeout=self.timeout,
        )
        r.raise_for_status()
        return [self._to_product(row) for row in r.json()]

    def get_product(self, product_id: int) -> ProductRecord | None:
        r = requests.get(
            f"{self.base_url}/products?id=eq.{int(product_id)}&select=*",
            headers=self._headers(),
            timeout=self.timeout,
        )
        r.raise_for_status()
        rows = r.json()
        return self._to_product(rows[0]) if rows else None

    def seed_if_empty(self, catalog: list[dict]) -> None:
        existing = self.list_products()
        if existing or not catalog:
            return
        payload = [
            {
                "nombre": item["nombre"],
                "slug": item["slug"],
                "descripcion": item.get("descripcion", ""),
                "descripcion_corta": item.get("descripcion_corta", ""),
                "precio": int(item["precio"]),
                "imagen": item.get("imagen", ""),
                "categoria": item.get("categoria", "utensilios"),
                "destacado": bool(item.get("destacado", False)),
                "stock": bool(item.get("stock", True)),
            }
            for item in catalog
        ]
        r = requests.post(
            f"{self.base_url}/products",
            headers=self._headers("return=minimal"),
            json=payload,
            timeout=self.timeout,
        )
        r.raise_for_status()

    def sync_catalog(self, catalog: list[dict]) -> None:
        payload = [
            {
                "nombre": item["nombre"],
                "slug": item["slug"],
                "descripcion": item.get("descripcion", ""),
                "descripcion_corta": item.get("descripcion_corta", ""),
                "precio": int(item["precio"]),
                "imagen": item.get("imagen", ""),
                "categoria": item.get("categoria", "utensilios"),
                "destacado": bool(item.get("destacado", False)),
                "stock": bool(item.get("stock", True)),
            }
            for item in catalog
        ]
        r = requests.post(
            f"{self.base_url}/products?on_conflict=slug",
            headers=self._headers("resolution=merge-duplicates,return=minimal"),
            json=payload,
            timeout=self.timeout,
        )
        r.raise_for_status()

    def create_product(self, data: dict) -> ProductRecord:
        r = requests.post(
            f"{self.base_url}/products",
            headers=self._headers("return=representation"),
            json=data,
            timeout=self.timeout,
        )
        r.raise_for_status()
        return self._to_product(r.json()[0])

    def update_product(self, product_id: int, data: dict) -> None:
        r = requests.patch(
            f"{self.base_url}/products?id=eq.{int(product_id)}",
            headers=self._headers("return=minimal"),
            json=data,
            timeout=self.timeout,
        )
        r.raise_for_status()

    def delete_product(self, product_id: int) -> None:
        r = requests.delete(
            f"{self.base_url}/products?id=eq.{int(product_id)}",
            headers=self._headers("return=minimal"),
            timeout=self.timeout,
        )
        r.raise_for_status()

    def create_order(self, order_payload: dict, items_payload: list[dict]) -> OrderRecord:
        r = requests.post(
            f"{self.base_url}/orders",
            headers=self._headers("return=representation"),
            json=order_payload,
            timeout=self.timeout,
        )
        r.raise_for_status()
        order_row = r.json()[0]
        order_id = order_row["id"]

        if items_payload:
            rows = [{**it, "order_id": order_id} for it in items_payload]
            ri = requests.post(
                f"{self.base_url}/order_items",
                headers=self._headers("return=representation"),
                json=rows,
                timeout=self.timeout,
            )
            ri.raise_for_status()
            order_row["order_items"] = ri.json()
        return self._to_order(order_row)

    def list_orders(self, limit: int | None = None) -> list[OrderRecord]:
        query = "select=*,order_items(*)&order=created_at.desc"
        if limit:
            query += f"&limit={int(limit)}"
        r = requests.get(
            f"{self.base_url}/orders?{query}",
            headers=self._headers(),
            timeout=self.timeout,
        )
        r.raise_for_status()
        return [self._to_order(row) for row in r.json()]

    def update_order(self, order_id: int, fields: dict) -> None:
        r = requests.patch(
            f"{self.base_url}/orders?id=eq.{int(order_id)}",
            headers=self._headers("return=minimal"),
            json=fields,
            timeout=self.timeout,
        )
        r.raise_for_status()
