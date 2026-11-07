"""Seed de productos. Funciona con SQLite local y con Supabase Postgres.

Uso local:
    python seed.py

Uso Supabase (PowerShell):
    $env:DATABASE_URL="postgresql://postgres.TU_REF:TU_PASSWORD@aws-0-us-east-1.pooler.supabase.com:6543/postgres?sslmode=require"
    python seed.py
"""
from app import app, ensure_db_initialized
from models import Product

with app.app_context():
    ok = ensure_db_initialized(force=True)
    if ok:
        total = Product.query.count()
        print(f"Base de datos lista y sincronizada con {total} productos.")
    else:
        print("Error: no se pudo inicializar la base de datos. Revisa DATABASE_URL.")
