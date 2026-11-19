# SelloClub — Especificación funcional y técnica (v1)

## 1. Visión
Que cualquier local pequeño tenga en 10 minutos un "club" de clientes con tarjeta de sellos digital que
**nunca se pierde**: vive en el Wallet del celular del cliente (Apple o Google) o en una página web.

Flujo en 4 pasos (es también el onboarding del producto):
1. **Créala** — el negocio diseña su tarjeta: nombre, logo, colores, ícono del sello, meta de sellos y recompensa.
2. **Publícala** — descarga un póster con QR para el mostrador.
3. **Tus clientes** — escanean, escriben nombre y correo, y la tarjeta se guarda en su Wallet.
4. **Míralo todo** — panel con métricas de visitas, retorno, nuevos miembros y horarios.

## 2. Actores y roles
| Actor | Qué hace |
|---|---|
| **Dueño** (`owner`) | Crea el negocio, diseña el programa, invita personal, ve métricas, ajusta sellos manualmente, exporta datos. |
| **Personal** (`staff`) | Inicia sesión en el celular del local, escanea tarjetas, suma sellos, canjea premios, busca clientes. No ve métricas ni configuración. |
| **Cliente / miembro** | No tiene contraseña. Se inscribe con nombre + correo y recibe su tarjeta. |
| **Superadmin** | Django admin para soporte. |

Un usuario puede pertenecer a varios negocios (selector de negocio en la barra superior).

## 3. Tipos de local y personalización
Al crear el negocio se elige una **categoría**, que solo sugiere valores por defecto (todo es editable):

| Categoría | Ícono sugerido | Meta sugerida | Recompensa sugerida |
|---|---|---|---|
| Cafetería | café | 8 | Un café gratis |
| Panadería | pan | 8 | Un pan dulce gratis |
| Restaurante | plato | 10 | Un plato fuerte gratis |
| Comida rápida | hamburguesa | 8 | Un combo gratis |
| Heladería | helado | 8 | Un helado gratis |
| Barbería / peluquería | tijera | 6 | Un corte gratis |
| Uñas / belleza | flor | 6 | Un servicio gratis |
| Lavadero de carros | gota | 6 | Un lavado gratis |
| Gimnasio / estudio | pesa | 10 | Una clase gratis |
| Tienda / minimercado | bolsa | 10 | 10% de descuento |
| Otro | estrella | 8 | (vacío, obligatorio llenarlo) |

**Set de íconos de sello** (SVG propios, línea simple, guardados en `static/stamps/`): café, pan, plato,
hamburguesa, pizza, helado, tijera, flor, gota, pesa, bolsa, estrella, corazón, check, hueso (mascotas), diente.
Se renderizan a PNG con Pillow (via `cairosvg` o pre-renderizados) para las imágenes del pase.

### Configuración del programa (editable por el dueño)
- `name` – nombre del club (por defecto "Club {negocio}")
- `stamps_required` – meta, entero 3–20
- `reward_title` – recompensa al cumplir la meta (obligatorio, máx. 40 caracteres) — ej. "Una concha gratis"
- `reward_description` – detalle opcional (máx. 200)
- `welcome_stamps` – sellos de bienvenida al inscribirse (0–2, por defecto 0)
- `allow_multiple_stamps` – permitir dar varios sellos en una visita (ej. compró 3 cafés), máx. `max_stamps_per_visit` (1–5)
- `stamp_cooldown_minutes` – tiempo mínimo entre sellos del mismo cliente (por defecto 60; 0 = sin límite). El dueño puede saltarlo.
- `reward_expiration_days` – opcional; si se define, el premio disponible vence N días después de ganarse
- `terms` – términos y condiciones (texto)
- Diseño: `background_color`, `foreground_color` (se calcula automáticamente por contraste, editable),
  `label_color`, `stamp_icon`, logo (del negocio), `strip_style` ("grid" por defecto)

## 4. Modelos de datos
Todos con `id` UUID, `created_at`, `updated_at`.

```
User (AbstractUser)            email único como login; first_name
Business                       owner FK User, name, slug único, category, logo (Image),
                               address, city, phone, instagram, timezone="America/Bogota",
                               is_active
Membership                     user FK, business FK, role [owner|staff]; unique(user,business)
StaffInvite                    business FK, email, token, role, expires_at, accepted_at
LoyaltyProgram                 business OneToOne (v1), campos de §3, design_version int,
                               google_class_id, is_active
Member                         business FK, program FK, name, email, phone(opc.),
                               consent_at, marketing_opt_in bool, source [poster|link|staff],
                               serial_number UUID único, short_code (10 chars únicos, sin
                               caracteres ambiguos), apple_auth_token (≥32 chars),
                               current_stamps, total_stamps, total_visits,
                               rewards_earned, rewards_redeemed, reward_available_at (nullable),
                               first_visit_at, last_visit_at, pass_updated_at,
                               google_object_id; unique(program, email)
CardEvent                      member FK, business FK, staff FK User (nullable),
                               kind [welcome|stamp|redeem|adjust|expire], stamps_delta int,
                               note, created_at (indexado). Es la fuente de verdad de visitas.
AppleDeviceRegistration        device_library_identifier, push_token, member FK;
                               unique(device_library_identifier, member)
```

Reglas:
- **Premios disponibles** = `current_stamps // stamps_required`. Los sellos sobrantes se conservan.
- Al **canjear**: `current_stamps -= stamps_required`, `rewards_redeemed += 1`, evento `redeem`.
- Una **visita** = un evento `stamp` (aunque sume varios sellos).
- Cambiar `stamps_required` no borra sellos de nadie; solo recalcula premios disponibles.
- Toda mutación de sellos pasa por `apps/stamps/services.py` dentro de `transaction.atomic()` con
  `select_for_update()` sobre el `Member`, y al final encola `update_member_passes(member_id)`.

## 5. Pantallas y flujos

### 5.1 Público
- **Landing** `/` — hero ("Tu club de clientes, en el celular de tus clientes"), los 4 pasos, ejemplos por
  tipo de local, CTA "Crea tu club gratis". Diseño propio, limpio, cálido.
- **Registro / login** `/cuenta/registro`, `/cuenta/ingresar`, recuperar contraseña.
- **Inscripción al club** `/u/<slug>/` (destino del QR del póster):
  - Logo, nombre del negocio, vista de la tarjeta, recompensa y meta ("Junta 8 sellos y gana: Un café gratis").
  - Formulario: nombre, correo, celular (opcional), checkbox obligatorio de autorización de tratamiento de datos
    (Ley 1581 de 2012, texto editable + enlace a `/u/<slug>/privacidad`), checkbox opcional de promociones.
  - Anti-abuso: honeypot + rate limit por IP (`django-ratelimit`, 10/hora).
  - Si el correo ya existe en ese programa: no duplicar; mostrar "Ya eres parte del club" y reenviar el enlace al correo.
  - Éxito `/u/<slug>/listo/<serial>`: botones **Agregar a Apple Wallet** (resaltado en iOS),
    **Agregar a Google Wallet** (resaltado en Android) y **Ver mi tarjeta en línea**. Botones oficiales de
    Apple/Google según sus guías de marca. Si un Wallet no está configurado, ocultar su botón.
  - Se envía correo con el enlace a la tarjeta web y los botones de Wallet.
- **Tarjeta web** `/c/<serial>/?t=<token firmado>` — réplica visual de la tarjeta (sellos, recompensa, QR,
  visitas), instalable como PWA (`manifest.json` por negocio), se refresca con HTMX cada 30 s.
  El token firmado (`django.core.signing`) evita que se adivinen tarjetas ajenas.

### 5.2 Panel del negocio (`/app/`, requiere login)
- **Onboarding** (wizard de 3 pasos al registrarse): Tu negocio → Tu tarjeta → Publícala.
- **Editor de tarjeta** `/app/tarjeta/`:
  - Izquierda: formulario (nombre del club, meta con slider 3–20, recompensa, ícono, paleta de colores
    predefinida + selector hex personalizado, logo, opciones avanzadas de §3).
  - Derecha: **vista previa en vivo** con pestañas **Apple | Google | En línea**, renderizada en el cliente con
    Alpine.js (mismos valores del formulario). La imagen de la cuadrícula de sellos se pide a
    `/app/tarjeta/preview-strip.png?...` con debounce de 400 ms.
  - Al guardar: `design_version += 1` y se encola la actualización de **todas** las tarjetas del programa
    (Apple push + Google PATCH de la clase).
- **Publícala** `/app/publicar/`: descargar póster PDF (carta y media carta), PNG cuadrado para redes,
  QR suelto en PNG/SVG, y enlace copiable de inscripción.
- **Escáner** `/app/escanear/` (pantalla principal para `staff`):
  - Cámara con `html5-qrcode`. El QR del cliente contiene `SC1:<short_code>`.
  - Al leer → `POST /app/api/scan/lookup` → muestra nombre, sellos `7/8`, premios disponibles, última visita.
  - Botones grandes: **+1 sello** (o selector +1…+N si `allow_multiple_stamps`) y **Canjear premio**
    (solo si hay premio disponible, con confirmación).
  - Si está en cooldown: aviso "Ya recibió sello hace 12 min"; el dueño puede forzar.
  - Alternativa sin cámara: buscar por código corto, correo o celular.
  - Inscribir cliente desde el mostrador (source=`staff`).
  - Feedback: vibración + sonido corto + animación del sello.
- **Clientes** `/app/clientes/`: tabla con búsqueda, filtros (con premio disponible, en riesgo, nuevos),
  detalle con historial de eventos, ajuste manual de sellos (con motivo obligatorio), reenviar tarjeta,
  exportar CSV.
- **Métricas** `/app/` (inicio del dueño) — ver §8.
- **Equipo** `/app/equipo/`: invitar por correo, roles, quitar acceso.
- **Configuración** `/app/negocio/`: datos del negocio, zona horaria, texto de privacidad.

## 6. Apple Wallet

### 6.1 Generación del `.pkpass` (`apps/wallet_apple/builder.py`)
- Tipo **`storeCard`**. `pass.json`:
  - `formatVersion: 1`, `passTypeIdentifier`, `teamIdentifier`, `serialNumber` = `member.serial_number`
  - `organizationName` = negocio, `description` = "Tarjeta de lealtad {negocio}", `logoText` = negocio
  - `backgroundColor`, `foregroundColor`, `labelColor` en formato `rgb(r, g, b)`
  - `webServiceURL` = `{SITE_URL}/wallet/apple`, `authenticationToken` = `member.apple_auth_token`
  - `barcodes: [{format: "PKBarcodeFormatQR", message: "SC1:<short_code>", messageEncoding: "iso-8859-1", altText: short_code}]`
  - `storeCard.headerFields`: `SELLOS` → `"7/8"`
  - `storeCard.secondaryFields`: `RECOMPENSA` → reward_title, `TE FALTAN` → "1 sello" / "¡Premio listo!",
    `MIEMBRO` → nombre
  - `storeCard.auxiliaryFields`: `VISITAS` → total_visits
  - Campo con `changeMessage` para generar la **notificación en pantalla de bloqueo**:
    - al sumar sello: `"Te falta %@ para {reward}"` / al completar: `"¡Ganaste {reward}! Muéstralo en caja"`
    - al canjear: `"Canjeaste tu premio. ¡A empezar de nuevo!"`
  - `backFields`: términos, dirección, teléfono, Instagram, enlace a la tarjeta web.
- Imágenes generadas con Pillow por miembro (cachear por hash de estado):
  - `strip.png` 375×123, `strip@2x.png` 750×246, `strip@3x.png` 1125×369 — **cuadrícula de sellos**
    (llenos/vacíos con el ícono elegido; la última casilla muestra un regalo).
  - `icon.png` 29×29 (@2x 58, @3x 87), `logo.png` máx. 160×50 (@2x 320×100) desde el logo del negocio.
- `manifest.json` con SHA-1 de cada archivo; `signature` = firma **PKCS#7 desacoplada (DER)** del manifest
  con el certificado del Pass Type ID + llave privada, incluyendo el certificado intermedio **Apple WWDR G4**
  (`cryptography.hazmat.primitives.serialization.pkcs7.PKCS7SignatureBuilder`,
  opciones `DetachedSignature` y `Binary`).
- Zip → respuesta `application/vnd.apple.pkpass`, `Content-Disposition: attachment; filename=tarjeta.pkpass`.

### 6.2 Web service de PassKit (`apps/wallet_apple/views.py`, base `/wallet/apple`)
Autenticación: header `Authorization: ApplePass <authenticationToken>`.
| Método | Ruta | Respuesta |
|---|---|---|
| POST | `/v1/devices/<deviceLibraryIdentifier>/registrations/<passTypeIdentifier>/<serialNumber>` | body `{pushToken}` → 201 nuevo, 200 existente, 401 |
| GET | `/v1/devices/<deviceLibraryIdentifier>/registrations/<passTypeIdentifier>?passesUpdatedSince=<tag>` | `{serialNumbers:[...], lastUpdated:"<tag>"}` o 204 |
| GET | `/v1/passes/<passTypeIdentifier>/<serialNumber>` | `.pkpass` con `Last-Modified`; 304 con `If-Modified-Since` |
| DELETE | `/v1/devices/<deviceLibraryIdentifier>/registrations/<passTypeIdentifier>/<serialNumber>` | 200 |
| POST | `/v1/log` | 200 (guardar en logger) |

`lastUpdated` = timestamp entero de `pass_updated_at`.

### 6.3 Push (APNs) (`apps/wallet_apple/apns.py`)
- `POST https://api.push.apple.com/3/device/<pushToken>` sobre HTTP/2 (`httpx[http2]`) con el **mismo certificado**
  del Pass Type ID, header `apns-topic: <passTypeIdentifier>`, body `{}`. (Los pases usan siempre APNs de producción.)
- Tarea Celery `push_apple_updates(member_id)`: actualiza `pass_updated_at` y notifica a todos los dispositivos
  registrados. Si APNs responde 410, borrar el registro.

### 6.4 Configuración
`APPLE_PASS_TYPE_ID`, `APPLE_TEAM_ID`, y certificado/llave/WWDR por ruta (`APPLE_PASS_CERT_PATH`,
`APPLE_PASS_KEY_PATH`, `APPLE_WWDR_CERT_PATH`) **o** en base64 (`APPLE_PASS_CERT_B64`, `APPLE_PASS_KEY_B64`,
`APPLE_WWDR_CERT_B64`) para Railway; `APPLE_PASS_KEY_PASSWORD` opcional. Si faltan → `APPLE_WALLET_ENABLED=False`.

## 7. Google Wallet (`apps/wallet_google/`)
- Autenticación con service account (`google-auth`), scope `https://www.googleapis.com/auth/wallet_object.issuer`,
  API base `https://walletobjects.googleapis.com/walletobjects/v1`.
- **LoyaltyClass** por programa: id `{ISSUER_ID}.program_{program_id_hex}`; `issuerName`, `programName`,
  `programLogo.sourceUri.uri` (URL pública del logo), `hexBackgroundColor`, `reviewStatus: "UNDER_REVIEW"`.
  Crear o hacer PATCH al guardar el editor.
- **LoyaltyObject** por miembro: id `{ISSUER_ID}.member_{serial_hex}`; `classId`, `state: "ACTIVE"`,
  `accountId` = short_code, `accountName` = nombre, `loyaltyPoints: {label: "Sellos", balance: {string: "7/8"}}`,
  `secondaryLoyaltyPoints` = premios disponibles, `barcode: {type: "QR_CODE", value: "SC1:<short_code>", alternateText}`,
  `heroImage` = URL pública de la imagen de cuadrícula de sellos, `textModulesData` (recompensa, te faltan,
  visitas), `linksModuleData` (tarjeta web).
- **Botón "Agregar a Google Wallet"**: JWT RS256 firmado con la llave de la service account,
  `{iss: <sa email>, aud: "google", typ: "savetowallet", origins: [SITE_URL], payload: {loyaltyObjects: [<objeto>]}}`
  → `https://pay.google.com/gp/v/save/<jwt>`.
- Al cambiar sellos: PATCH del objeto. Al completar meta: `addMessage` con `messageType: "TEXT_AND_NOTIFY"`
  (respetar el límite de notificaciones de Google; si falla, solo actualizar).
- Config: `GOOGLE_WALLET_ISSUER_ID`, `GOOGLE_WALLET_SA_JSON_B64` (o `_PATH`). Si faltan → deshabilitado.
- Las imágenes deben ser **URLs públicas HTTPS** → servir `/media/strips/<hash>.png` desde el storage público.

## 8. Métricas (`apps/analytics/`)
Selector de período: **30 días | 90 días | 1 año**, comparación contra el período anterior (flecha y %).
Todas las consultas filtran por negocio y usan su zona horaria. Calcular con ORM/SQL agregado (nada en Python fila por fila).

| Tarjeta | Definición |
|---|---|
| **Vienen** | Miembros con ≥1 visita en el período "de N miembros" totales |
| **Visitas** | Eventos `stamp` en el período · "X por miembro" (visitas / miembros activos) |
| **Miembros nuevos** | Miembros creados en el período |
| **Regresan** | % de miembros activos en el período con ≥2 visitas |
| **Premios canjeados** | Eventos `redeem` en el período |

Gráficas (Chart.js):
- **Visitas por semana** (últimas 12 semanas): barras apiladas **primera visita** vs **regreso**.
- **Cuándo vienen**: mapa de calor día de la semana × hora.
- Listas: **Top clientes** (más visitas), **En riesgo** (≥3 visitas históricas y sin venir hace >30 días),
  **Con premio sin canjear**.

## 9. Póster (`apps/public/poster.py`, WeasyPrint)
Tamaños carta y media carta (y "tent card" doblable). Contenido: logo, "Únete al club de {negocio}",
"Junta {N} sellos y gana: {recompensa}", QR grande a `/u/<slug>/`, "Escanéalo con la cámara de tu celular",
pie con el nombre de la app. Colores del programa. También PNG 1080×1080 para redes.

## 10. Seguridad y privacidad
- Aislamiento multi-tenant con un middleware que fija `request.business` desde la membresía del usuario
  y mixins `BusinessRequiredMixin` / `OwnerRequiredMixin`. Tests de acceso cruzado para cada vista.
- `short_code` aleatorio de 10 caracteres (alfabeto sin 0/O/1/I): no se puede adivinar.
- El escáner solo acepta códigos de miembros del negocio del usuario.
- Rate limit en inscripción, login y endpoints públicos.
- Consentimiento de tratamiento de datos (Ley 1581) guardado con fecha (`consent_at`); el cliente puede pedir
  borrado → acción "Eliminar cliente" (anonimiza y revoca pases).
- CSRF en todo excepto el web service de Apple (que usa su token).
- Auditoría: todo ajuste manual queda como `CardEvent` con `staff` y `note`.

## 11. Estructura del repo
```
selloclub/
├── CLAUDE.md
├── README.md                 # setup local, credenciales Apple/Google, deploy
├── Makefile
├── docker-compose.yml        # postgres 16 + redis 7
├── requirements/{base,dev,prod}.txt
├── .env.example
├── manage.py
├── config/{settings/{base,dev,prod,test}.py, urls.py, celery.py, wsgi.py}
├── apps/
│   ├── accounts/       # User, registro, login, invitaciones
│   ├── businesses/     # Business, Membership, middleware tenant, onboarding
│   ├── programs/       # LoyaltyProgram, editor, preview
│   ├── members/        # Member, inscripción, tarjeta web, CSV
│   ├── stamps/         # CardEvent, services (add_stamps, redeem, adjust), escáner + API
│   ├── wallet_apple/   # builder, images, web service, apns, tasks
│   ├── wallet_google/  # client, jwt, tasks
│   ├── analytics/      # queries + dashboard
│   └── public/         # landing, póster, privacidad
├── templates/ static/ (stamps/*.svg, js/, css/)
├── docs/{SPEC.md, PROGRESS.md, DECISIONES.md}
└── tests/  (o tests/ dentro de cada app)
```

## 12. Fases de implementación (hacerlas todas, en orden)
| Fase | Entregable | Criterio de "hecho" |
|---|---|---|
| **0. Base** | Proyecto Django, settings por entorno, docker-compose, Makefile, Tailwind, Celery, ruff, pytest, layout base, `.env.example` | `make test` y `make lint` pasan; `runserver` muestra página base |
| **1. Cuentas y negocio** | User por email, registro/login, Business, Membership, middleware tenant, wizard paso 1, equipo e invitaciones | Tests de registro, invitación y aislamiento |
| **2. Programa y editor** | LoyaltyProgram, defaults por categoría, íconos SVG, editor con vista previa en vivo (Apple/Google/En línea), generador de imagen de cuadrícula | Preview cambia en vivo; tests de validación (meta 3–20, recompensa obligatoria) |
| **3. Inscripción y tarjeta web** | `/u/<slug>/`, Member, consentimiento, deduplicación, correo, tarjeta web PWA con QR | Flujo completo en celular; tests de duplicados y rate limit |
| **4. Escáner y sellos** | services de sellos (atomic + lock), cooldown, canje, escáner con cámara, búsqueda manual, clientes, ajuste manual, CSV | Tests de concurrencia básica, cooldown, canje con sobrantes, permisos staff |
| **5. Apple Wallet** | builder .pkpass, imágenes, firma, web service completo, APNs, tareas | Tests: estructura de pass.json, manifest válido, firma verificable con certificado de prueba generado en el test, endpoints con auth correcta/incorrecta, push mockeado |
| **6. Google Wallet** | clase, objeto, JWT de guardado, PATCH al cambiar, mensajes | Tests con cliente HTTP mockeado; JWT decodificable con la llave pública de prueba |
| **7. Publicar** | póster PDF (carta, media carta, tent card), PNG redes, QR suelto | PDFs se generan en tests sin error |
| **8. Métricas** | queries + dashboard con tarjetas, gráficas, listas | Tests de cada métrica con datos controlados (incluida zona horaria) |
| **9. Pulido y deploy** | landing, `seed_demo` ("Panadería Sol", ~240 miembros, 12 semanas de visitas realistas), páginas de error, README con guía de credenciales, `Procfile`/`railway.json` (web + worker), settings prod (R2/S3, whitenoise, seguridad) | `seed_demo` deja el dashboard lleno; checklist de deploy en README |

## 13. Fuera de alcance v1 (roadmap)
Cobro de suscripciones (Stripe / Mercado Pago / Wompi), varias sucursales, premios intermedios
(ej. 5 sellos = bebida, 10 = combo), programa por puntos/monto, campañas por correo/WhatsApp,
referidos, cumpleaños, app nativa para el escáner, multi-idioma.

## Apéndice A — Cómo obtener credenciales (copiar al README)
**Apple Wallet**
1. Inscribirse en el Apple Developer Program.
2. Certificates, Identifiers & Profiles → Identifiers → **Pass Type IDs** → crear `pass.<tu-dominio>.club`.
3. Generar CSR:
   `openssl genrsa -out pass.key 2048`
   `openssl req -new -key pass.key -out pass.csr -subj "/emailAddress=tu@correo.com/CN=SelloClub/C=CO"`
4. En el Pass Type ID → Create Certificate → subir `pass.csr` → descargar `pass.cer`.
5. `openssl x509 -inform DER -in pass.cer -out pass.pem`
6. Descargar **Apple WWDR CA G4** → `openssl x509 -inform DER -in AppleWWDRCAG4.cer -out wwdr.pem`
7. Para Railway: `base64 -i pass.pem`, `base64 -i pass.key`, `base64 -i wwdr.pem` → variables `*_B64`.
8. `APPLE_TEAM_ID` = Team ID de la cuenta.

**Google Wallet**
1. Google Pay & Wallet Console → Google Wallet API → obtener **Issuer ID**.
2. Google Cloud Console → activar **Google Wallet API** → crear service account → llave JSON.
3. En Pay & Wallet Console → Users → agregar el correo de la service account como Developer.
4. `base64 -i key.json` → `GOOGLE_WALLET_SA_JSON_B64`. En modo demo solo funciona con cuentas de prueba;
   pedir acceso de publicación cuando esté lista.
