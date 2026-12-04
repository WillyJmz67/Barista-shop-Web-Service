"""Script de inicialización y sincronización del catálogo de productos.

Funciona tanto en SQLite local como con Supabase (PostgreSQL o API REST).

Uso local:
    python seed.py

Uso con Supabase desde PowerShell:
    $env:DATABASE_URL="postgresql://postgres.TU_PROJECT_REF:TU_PASSWORD@aws-0-us-east-1.pooler.supabase.com:6543/postgres?sslmode=require"
    python seed.py
"""
from app import app, ensure_backend_ready, store_list_products

with app.app_context():
    mode = ensure_backend_ready(force=True)
    prods = store_list_products()
    print(f"Modo activo: {mode} | Productos disponibles: {len(prods)}")
