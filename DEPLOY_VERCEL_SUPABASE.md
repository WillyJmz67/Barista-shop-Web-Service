# Guía Rápida: Despliegue en Vercel + Supabase — Café & Barista

## 1. Preparar Supabase (2 minutos)

1. Abre tu proyecto en [Supabase](https://supabase.com) y ve a **SQL Editor > New query**.
2. Pega todo el contenido de `supabase/schema.sql` y pulsa **Run** (crea las tablas `products`, `orders` y `order_items`).
3. Obtén tus credenciales (la app soporta **ambos** métodos automáticamente):
   - **Método 1 — Connection Pooler (`DATABASE_URL`)**: Haz clic en el botón **Connect** (arriba en Supabase) > pestaña **ORM / URI** > selecciona **Transaction Pooler (puerto 6543)** o **Session Pooler (puerto 5432)**:
     ```text
     postgresql://postgres.TU_PROJECT_REF:TU_PASSWORD@aws-0-us-east-1.pooler.supabase.com:6543/postgres?sslmode=require
     ```
     > **Importante:** En Vercel **no uses** la conexión directa `db.TU_REF.supabase.co:5432` porque esa dirección es exclusivamente IPv6 y las funciones de Vercel solo tienen salida IPv4. Usa siempre `*.pooler.supabase.com` o el Método 2.
   - **Método 2 — API HTTPS (`SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY`)**: En **Project Settings > API**, copia **Project URL** y la clave **`service_role`** (o `anon`). También funciona automáticamente si instalas la **Integración oficial de Supabase en Vercel** (que inyecta `POSTGRES_URL`, `SUPABASE_URL` y `SUPABASE_SERVICE_ROLE_KEY` sola).

## 2. Configurar Variables en Vercel

En tu proyecto de Vercel ve a **Settings > Environment Variables** y define:

- `DATABASE_URL` *(o `SUPABASE_URL` + `SUPABASE_SERVICE_ROLE_KEY`)*
- `ADMIN_PASSWORD` = tu contraseña para entrar a `/admin`
- `WHATSAPP_NUMBER` = ej. `573173169936`
- `FLASK_SECRET_KEY` = cadena aleatoria larga

Haz **Redeploy** en Vercel (o `git push` a `main`). En el primer arranque, si la tabla `products` está vacía, la aplicación cargará automáticamente los **16 productos** con sus fotografías de estudio.

## 3. Verificación en Producción

- Abre `https://tu-dominio.vercel.app/api/health` → verás `"supabase_connected": true` y `"storage_mode": "supabase_postgres"` (o `"supabase_rest"`). Si falta alguna variable en Vercel, el campo `"hint"` te indicará exactamente cuál agregar.
- Abre `https://tu-dominio.vercel.app/admin` → verás el indicador verde **Conectado a Supabase**.
