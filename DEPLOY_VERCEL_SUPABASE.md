# Deploy en Vercel + Supabase — Café & Barista

## 1. Supabase: obtener la URL de conexión

1. Entra a https://supabase.com y abre tu proyecto (o crea uno nuevo).
2. Haz clic en el botón **Connect** (arriba) o ve a **Project Settings > Database > Connection string > URI**.
3. Copia la URL del **Transaction Pooler (puerto 6543)** o **Session Pooler (puerto 5432)** y reemplaza `[YOUR-PASSWORD]` por la contraseña de tu base de datos:
   ```text
   postgresql://postgres.TU_REF:TU_PASSWORD@aws-0-us-east-1.pooler.supabase.com:6543/postgres?sslmode=require
   ```
   > **Nota:** La aplicación ahora crea las tablas automáticamente (`products`, `orders`, `order_items`), limpia parámetros incompatibles con `psycopg2` (como `?pgbouncer=true` o `?supa=...`), codifica caracteres especiales en la contraseña y carga los 16 productos iniciales automáticamente si la tabla está vacía. También puedes ejecutar `supabase/schema.sql` manualmente en el SQL Editor si lo prefieres.

## 2. Vercel: variables de entorno y despliegue

1. En tu proyecto de Vercel ve a **Settings > Environment Variables** y agrega:
   - `DATABASE_URL` = tu URI de conexión de Supabase (o usa la integración de Supabase en Vercel que define `POSTGRES_URL`, soportada automáticamente)
   - `FLASK_SECRET_KEY` = cadena aleatoria larga
   - `ADMIN_PASSWORD` = tu contraseña para `/admin`
   - `WHATSAPP_NUMBER` = `573173169936`
   - `SHOP_NAME` = `Café & Barista`
   - `SHOP_LOCATION` = `Villavicencio, Colombia`
   - `MP_ACCESS_TOKEN` = *(opcional; si se deja vacío, la compra se confirma directamente por WhatsApp)*
2. Haz **Redeploy** (o haz `git push` a `main`).
3. Verifica el estado en:
   - `https://tu-dominio.vercel.app/api/health` → `{"db":"up","engine":"postgresql","ok":true,"products_count":16,"using_fallback":false}`
   - `https://tu-dominio.vercel.app/api/productos` → catálogo JSON completo
   - `https://tu-dominio.vercel.app/admin` → panel de administración

## 3. Desarrollo local

```powershell
pip install -r requirements.txt
python seed.py
python app.py
# Abre http://localhost:5000
```
