# SelloClub

Tarjetas de lealtad digitales por sellos para cualquier local: cafeterías, panaderías, barberías,
restaurantes, lavaderos, gimnasios, tiendas…

- El **negocio** diseña su tarjeta (logo, colores, ícono, meta de sellos, recompensa), imprime un póster con QR
  y ve sus métricas.
- El **cliente** escanea el QR, escribe nombre y correo y guarda la tarjeta en **Apple Wallet**, **Google
  Wallet** o en la **web** (PWA). No descarga ninguna app.
- El **personal** escanea el QR del cliente desde el celular para sumar sellos y entregar premios.

Es un servicio web (Django + HTMX + Alpine.js + Tailwind). No es una app de tienda.

---

## 1. Instalación local

Requisitos: Python 3.12, [uv](https://docs.astral.sh/uv/) (o pip) y, en macOS, `brew install pango cairo`
(lo usan WeasyPrint y cairosvg). Docker es opcional.

```bash
cp .env.example .env            # edita SECRET_KEY y SITE_URL
uv venv -p 3.12 .venv
make install                    # instala requirements/dev.txt
docker compose up -d            # opcional: Postgres 16 + Redis 7
make migrate
python manage.py seed_demo      # crea "Panadería Sol" con 240 clientes y 12 semanas de visitas
make run                        # servidor + Tailwind en modo watch → http://localhost:8000
make worker                     # (opcional) Celery, solo si configuraste REDIS_URL
```

Sin Docker: deja `DATABASE_URL` y `REDIS_URL` vacíos en `.env`. Se usará SQLite y las tareas correrán en el
mismo proceso, sin worker.

Usuarios de ejemplo después de `seed_demo`:

| Rol | Correo | Contraseña |
|---|---|---|
| Dueña | `demo@selloclub.co` | `demo12345` |
| Cajero | `cajero@selloclub.co` | `demo12345` |

Página pública de inscripción: `http://localhost:8000/u/panaderia-sol/`

Otros comandos:

```bash
make test                       # pytest (150+ pruebas)
make lint                       # ruff check + ruff format --check
make css                        # compila Tailwind una vez
python manage.py render_stamp_icons   # vuelve a generar los PNG de los íconos si editas un SVG
python manage.py createsuperuser      # acceso a /admin/
```

> **macOS:** el Makefile exporta `DYLD_FALLBACK_LIBRARY_PATH=/opt/homebrew/lib` para que Python encuentre
> Pango y Cairo de Homebrew. Si corres `pytest` a mano, usa `python -m pytest` (no `.venv/bin/pytest`).

---

## 2. ¿Cuánto cuesta poner las tarjetas en los celulares?

| Opción | Costo | Notas |
|---|---|---|
| **Tarjeta web (PWA)** | Gratis | Siempre disponible. Se guarda con "Agregar a pantalla de inicio". Tiene QR, se actualiza sola y celebra cada sello con una animación. |
| **Google Wallet** | Gratis | Un solo Issuer ID para toda la plataforma. |
| **Apple Wallet** | USD 99/año | Apple Developer Program. **Lo paga SelloClub una sola vez**: un único Pass Type ID firma las tarjetas de todos los negocios. Los negocios no pagan nada ni necesitan cuenta de Apple. |

Si una credencial falta, ese botón no aparece y todo lo demás sigue funcionando.

---

## 3. Variables de entorno

Todas están en `.env.example`. Las más importantes:

| Variable | Para qué |
|---|---|
| `SECRET_KEY` | Obligatoria en producción. Una cadena larga y aleatoria. |
| `SITE_URL` | URL pública **con https**, sin `/` final (p. ej. `https://selloclub.co`). Se usa en QR, correos y pases. |
| `ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS` | Tu dominio (`selloclub.co`, `https://selloclub.co`). |
| `DATABASE_URL` | Postgres. Vacío = SQLite local. |
| `REDIS_URL` | Redis para Celery y caché. Vacío = tareas inline. |
| `EMAIL_BACKEND`, `DEFAULT_FROM_EMAIL`, `RESEND_API_KEY` / `POSTMARK_SERVER_TOKEN` / `BREVO_API_KEY` | Correo vía django-anymail. P. ej. `EMAIL_BACKEND=anymail.backends.resend.EmailBackend`. |
| `APPLE_*` | Apple Wallet (ver §4). |
| `GOOGLE_WALLET_*` | Google Wallet (ver §4). |
| `AWS_*` | Bucket S3 o Cloudflare R2 para logos e imágenes públicas. Recomendado en producción. |
| `MEDIA_ROOT` | Si no usas S3/R2: carpeta de un volumen persistente (p. ej. `/data/media`). |

---

## 4. Cómo obtener las credenciales

### Apple Wallet
1. Inscríbete en el [Apple Developer Program](https://developer.apple.com/programs/) (USD 99/año).
2. Certificates, Identifiers & Profiles → Identifiers → **Pass Type IDs** → crea `pass.<tu-dominio>.club`.
3. Genera el CSR:
   ```bash
   openssl genrsa -out pass.key 2048
   openssl req -new -key pass.key -out pass.csr -subj "/emailAddress=tu@correo.com/CN=SelloClub/C=CO"
   ```
4. En el Pass Type ID → **Create Certificate** → sube `pass.csr` → descarga `pass.cer`.
5. `openssl x509 -inform DER -in pass.cer -out pass.pem`
6. Descarga **Apple WWDR CA G4** desde [apple.com/certificateauthority](https://www.apple.com/certificateauthority/)
   → `openssl x509 -inform DER -in AppleWWDRCAG4.cer -out wwdr.pem`
7. Para Railway: `base64 -i pass.pem`, `base64 -i pass.key`, `base64 -i wwdr.pem` → pega el resultado en
   `APPLE_PASS_CERT_B64`, `APPLE_PASS_KEY_B64` y `APPLE_WWDR_CERT_B64`.
   En local también puedes usar rutas: `APPLE_PASS_CERT_PATH`, `APPLE_PASS_KEY_PATH`, `APPLE_WWDR_CERT_PATH`.
8. `APPLE_PASS_TYPE_ID` = el identificador del paso 2. `APPLE_TEAM_ID` = el Team ID de tu cuenta
   (Membership details).

Apple exige HTTPS en `SITE_URL` para registrar los dispositivos y recibir actualizaciones push.

### Google Wallet
1. [Google Pay & Wallet Console](https://pay.google.com/business/console) → Google Wallet API → copia el
   **Issuer ID** → `GOOGLE_WALLET_ISSUER_ID`.
2. [Google Cloud Console](https://console.cloud.google.com/) → activa **Google Wallet API** → IAM → crea una
   *service account* → Keys → crea una llave **JSON**.
3. En Pay & Wallet Console → **Users** → agrega el correo de la service account como *Developer*.
4. `base64 -i key.json` → `GOOGLE_WALLET_SA_JSON_B64` (o `GOOGLE_WALLET_SA_JSON_PATH` en local).
5. En modo demo solo funciona con cuentas de prueba agregadas en la consola. Cuando estés listo, pide
   **acceso de publicación** desde la consola.

Google descarga los logos y la imagen de sellos desde URLs públicas HTTPS. Configura un bucket público
(R2/S3) o un volumen con `MEDIA_ROOT`.

### Correo
Crea una cuenta en [Resend](https://resend.com), [Postmark](https://postmarkapp.com) o
[Brevo](https://www.brevo.com), verifica tu dominio y configura `EMAIL_BACKEND` y la API key.
Sin esto, los correos se imprimen en la consola.

### Insignias oficiales de Wallet
`static/wallet/` trae insignias provisionales. Antes de lanzar, reemplázalas por las oficiales en español:
[Apple](https://developer.apple.com/wallet/add-to-apple-wallet-guidelines/) y
[Google](https://developers.google.com/wallet/generic/resources/brand-guidelines). Usa los mismos nombres de
archivo.

---

## 5. Despliegue en Railway (web + worker + Postgres + Redis)

1. Sube el repositorio a GitHub.
2. En Railway: **New Project → Deploy from GitHub repo**. Este primer servicio será **web** y usa
   `railway.json` (Dockerfile, migraciones al arrancar, healthcheck `/health/`).
3. **+ New → Database → PostgreSQL** y **+ New → Database → Redis**.
4. En el servicio web → Variables:
   ```
   DATABASE_URL=${{Postgres.DATABASE_URL}}
   REDIS_URL=${{Redis.REDIS_URL}}
   SECRET_KEY=<cadena larga aleatoria>
   SITE_URL=https://tu-dominio.com
   ALLOWED_HOSTS=tu-dominio.com,.up.railway.app
   CSRF_TRUSTED_ORIGINS=https://tu-dominio.com
   EMAIL_BACKEND=anymail.backends.resend.EmailBackend
   RESEND_API_KEY=...
   DEFAULT_FROM_EMAIL=SelloClub <hola@tu-dominio.com>
   # + APPLE_*, GOOGLE_WALLET_*, AWS_* (R2) según tengas
   ```
5. **Worker:** + New → GitHub repo (el mismo) → Settings → *Config-as-code path* = `railway.worker.json`.
   Copia las mismas variables (o usa *Shared Variables*). El worker corre Celery con beat (`-B`) para vencer
   premios cada 6 horas.
6. **Archivos (logos, imágenes de sellos):** lo recomendado es un bucket de Cloudflare R2 público
   (`AWS_STORAGE_BUCKET_NAME`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`,
   `AWS_S3_ENDPOINT_URL=https://<account>.r2.cloudflarestorage.com`, `AWS_S3_CUSTOM_DOMAIN=<dominio público del bucket>`).
   Alternativa: un Volume de Railway montado en `/data` y `MEDIA_ROOT=/data/media`.
7. Settings → Networking → **Custom Domain** → apunta tu dominio (CNAME) y espera el certificado HTTPS.
8. Crea el superusuario: `railway run python manage.py createsuperuser`.
   Opcional: `railway run python manage.py seed_demo`.

### Checklist de despliegue
- [ ] `SECRET_KEY` larga y única; `DEBUG` sin definir (prod lo fuerza a `False`)
- [ ] `SITE_URL` con https y el dominio final
- [ ] `ALLOWED_HOSTS` y `CSRF_TRUSTED_ORIGINS` con tu dominio
- [ ] Postgres y Redis conectados (`DATABASE_URL`, `REDIS_URL`)
- [ ] Servicio worker corriendo (`railway.worker.json`)
- [ ] Correo transaccional configurado y dominio verificado
- [ ] Bucket R2/S3 público, o volumen con `MEDIA_ROOT`
- [ ] Apple: `APPLE_*` cargadas y prueba de agregar una tarjeta desde un iPhone
- [ ] Google: `GOOGLE_WALLET_*` cargadas, cuenta de prueba agregada y luego acceso de publicación
- [ ] Insignias oficiales de Wallet en `static/wallet/`
- [ ] `python manage.py check --deploy` sin errores

---

## 6. Estructura

```
apps/
  core/          utilidades: modelo base UUID, colores, códigos, correo, encolado seguro
  accounts/      usuario por correo, registro, login, invitaciones
  businesses/    negocio, membresías, middleware multi-tenant, onboarding, equipo
  programs/      programa de lealtad, editor con vista previa, imágenes de sellos, publicar
  members/       inscripción pública, tarjeta web PWA, gestión de clientes, CSV
  stamps/        servicios de sellos (atómicos), escáner y su API
  wallet_apple/  .pkpass firmado, web service de PassKit, APNs
  wallet_google/ clase y objeto de Google Wallet, JWT de guardado
  analytics/     métricas y dashboard
  public/        landing, póster PDF, PNG de redes, seed_demo, páginas de error
docs/            SPEC.md, PROGRESS.md, DECISIONES.md
```

Animaciones: [Motion](https://motion.dev) (sellos que caen, entradas, contadores), `canvas-confetti` al
ganar un premio, y vibración y sonido en el escáner. Todo respeta `prefers-reduced-motion`.
