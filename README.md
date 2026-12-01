# SelloClub

Tarjetas de lealtad digitales por sellos para cualquier local: cafeterías, panaderías, barberías,
restaurantes, lavaderos, gimnasios, tiendas…

> **English summary:** Multi-tenant SaaS for digital stamp loyalty cards. Businesses design their card and print a QR poster; customers scan it and save the card to **Apple Wallet**, **Google Wallet** or a PWA, with no app to download; staff scan the customer's QR to add stamps and redeem rewards. Built with Django, HTMX, Alpine.js and Tailwind, PostgreSQL, Redis + Celery (optional), Docker, and deploy configs for Railway and Render. Includes an automated test suite.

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
| `MEDIA_BACKEND` | `db` (por defecto: archivos dentro de Postgres, ideal en hosting gratis), `disk` (volumen + `MEDIA_ROOT`). Si defines `AWS_STORAGE_BUCKET_NAME` se usa S3/R2. |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | SMTP, p. ej. Gmail con contraseña de aplicación. |
| `CRON_SECRET` | Clave para `/cron/` (tareas periódicas sin worker). |
| `AWS_*` | Bucket S3 o Cloudflare R2 (opcional). |
| `MEDIA_ROOT` | Carpeta del volumen si `MEDIA_BACKEND=disk`. |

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

### Apple Wallet sin cuenta de Apple (WalletWallet)
Si no tienes certificado de Apple, el botón "Agregar a Apple Wallet" puede usar
[WalletWallet](https://www.walletwallet.dev), que firma la tarjeta con su propio certificado y empuja las
actualizaciones al iPhone.
1. Crea una cuenta en walletwallet.dev y copia tu API key (`ww_live_...`) → `WALLETWALLET_API_KEY`.
2. **Plan gratis:** 1.000 creaciones o actualizaciones al mes. Según sus términos es **solo para uso personal,
   no comercial**. No permite colores ni logo propios: la app elige el color de su paleta más parecido al
   del programa.
3. **Plan Pro (USD 39/mes):** uso comercial, tu color, tu logo y la imagen de sellos. Pon
   `WALLETWALLET_PRO=True`.
4. Si más adelante configuras tu propio certificado (`APPLE_*`), la app lo usa en lugar de WalletWallet.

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

### Pagos en línea (Wompi)
Los dueños pagan su mensualidad desde «Mi plan» (Nequi, PSE, tarjeta o Bancolombia) y el plan se renueva solo.
1. Crea la cuenta en [Wompi](https://comercios.wompi.co) (persona natural: RUT y cuenta bancaria a tu nombre).
2. En **Desarrolladores** copia la llave pública y los secretos de **Integridad** y **Eventos** a
   `WOMPI_PUBLIC_KEY`, `WOMPI_INTEGRITY_SECRET` y `WOMPI_EVENTS_SECRET`. Con llaves `pub_test_…` usa el sandbox.
3. En **Desarrolladores → URL de eventos** pon `https://TU-DOMINIO/pagos/wompi/eventos/` (una para pruebas y
   otra para producción).
4. Haz un pago de prueba con las tarjetas o Nequi de prueba de Wompi y revisa que «pagado hasta» avance un mes.
Sin llaves, «Mi plan» muestra solo las opciones manuales (link, WhatsApp e instrucciones).

### Insignias oficiales de Wallet
`static/wallet/` trae insignias provisionales. Antes de lanzar, reemplázalas por las oficiales en español:
[Apple](https://developer.apple.com/wallet/add-to-apple-wallet-guidelines/) y
[Google](https://developers.google.com/wallet/generic/resources/brand-guidelines). Usa los mismos nombres de
archivo.

---

## 5. Despliegue casi gratis (recomendado para empezar)

| Pieza | Servicio | Costo |
|---|---|---|
| App web | [Render](https://render.com) plan *Free* (Docker, HTTPS incluido en `*.onrender.com`) | $0 |
| Base de datos | [Neon](https://neon.com) plan *Free* (Postgres, no vence) | $0 |
| Logos e imágenes | Dentro de Postgres (`MEDIA_BACKEND=db`) | $0 |
| Correo | Gmail con "contraseña de aplicación" (≈500 correos/día) | $0 |
| Tareas periódicas | [cron-job.org](https://cron-job.org) llamando a `/cron/?key=...` | $0 |
| Google Wallet | Cuenta de emisor | $0 |
| Apple Wallet | Opcional: Apple Developer como persona natural | USD 99/año |

No necesitas Redis ni worker: sin `REDIS_URL` las tareas corren dentro de la app.

**Pasos:**
1. Sube el repo a GitHub (privado está bien).
2. **Neon:** crea un proyecto → copia la *connection string* (`postgresql://...?sslmode=require`).
3. **Gmail:** activa la verificación en 2 pasos → [Contraseñas de aplicaciones](https://myaccount.google.com/apppasswords)
   → crea una para "SelloClub" (16 letras).
4. **Render:** New → **Blueprint** → elige el repo (usa `render.yaml`). Llena `DATABASE_URL` (Neon),
   `EMAIL_HOST_USER` (tu Gmail), `EMAIL_HOST_PASSWORD` (la contraseña de aplicación),
   `DEFAULT_FROM_EMAIL` (`SelloClub <tucorreo@gmail.com>`) y, cuando las tengas, las de Google Wallet.
   `SECRET_KEY` y `CRON_SECRET` se generan solas. `SITE_URL` y `ALLOWED_HOSTS` se toman del dominio de Render.
5. Cuando termine el deploy: Render → Shell → `python manage.py createsuperuser`.
6. **cron-job.org** (gratis): crea dos tareas:
   - cada 10 minutos: `https://<tu-app>.onrender.com/health/` → evita que el plan gratis se duerma
     (si se duerme, la primera visita tarda ~1 minuto).
   - cada día: `https://<tu-app>.onrender.com/cron/?key=<CRON_SECRET>` → vence premios.

**Límites del plan gratis:** Render da 750 horas/mes (alcanza para 1 app 24/7) y ~5 GB de tráfico/mes; Neon
da 1 GB de base de datos. Para un emprendimiento con decenas de negocios alcanza de sobra. Cuando crezca,
Render Starter (USD 7/mes) quita el reposo y los límites.

## 6. Despliegue en Railway (alternativa de pago, web + worker + Postgres + Redis)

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

## 7. Vender a varios negocios con una sola instalación

SelloClub es multi-negocio: **un solo deploy sirve para todos tus clientes**. No hay que crear un servidor
por cliente. Cada negocio tiene su panel, su tarjeta, su póster, su página `/u/<nombre-del-negocio>/` y su
base de clientes, separada de las demás.

**Flujo de venta (por defecto, `PUBLIC_SIGNUP=False`):**
1. La gente llega por redes a la página de inicio y llena **"Agenda una demo"** (visita, reunión o llamada).
2. Te llega un correo (`CONTACT_EMAIL`) y la solicitud aparece en **`/plataforma/`**, con un botón de WhatsApp.
3. Haces la visita o la reunión. Cuando el negocio paga, en `/plataforma/` tocas **"Crear cuenta"**: se crean
   el usuario del dueño y su negocio, y al dueño le llega un correo para elegir su contraseña. El mismo enlace
   lo puedes mandar por WhatsApp.
4. El dueño entra con su correo y su contraseña, diseña la tarjeta e imprime el póster.

Para entrar a `/plataforma/` tu usuario debe ser *staff*: `python manage.py createsuperuser`.
Si algún día quieres registro abierto: `PUBLIC_SIGNUP=True` (opcionalmente con `SIGNUP_CODE`).
- **Clientes que no pagan:** en `/admin/` → Negocios, desmarca "activo" o usa la acción "Suspender". El
  panel muestra "pausado", el escáner deja de funcionar y la página de inscripción se oculta. Los datos se
  conservan; al reactivarlo sigue todo igual.
- Un mismo dueño puede tener varios negocios y cambiar entre ellos desde el menú superior.

## 8. Estructura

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
