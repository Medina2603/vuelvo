# Decisiones

Decisiones que no estaban en la spec, o que se apartan de ella, con su motivo.

1. **El producto es un servicio web, no una app de tienda.** El dueño pidió animaciones "tipo React Native",
   pero aclaró que es un servicio web para ver clientes y poner sellos. Por eso no se usa React Native. Las
   animaciones se hacen en la web con **Motion** (motion.dev, vía CDN), CSS keyframes y `canvas-confetti`:
   el sello "cae" con rebote, hay confeti al completar la meta, vibración y sonido en el escáner, y
   entradas suaves en las páginas. Todo respeta `prefers-reduced-motion`.
2. **Agregar tarjetas al celular sin pagar mucho:**
   - **Google Wallet es gratis**: un solo Issuer ID para toda la plataforma.
   - **Apple Wallet exige el Apple Developer Program (USD 99/año)**. No hay forma legítima de firmar pases
     sin él, pero **lo paga SelloClub una sola vez para todos los negocios**: un único Pass Type ID firma
     las tarjetas de todos. Los negocios no pagan nada ni necesitan cuenta de Apple.
   - **Alternativa gratis siempre disponible**: la tarjeta web es una PWA ("Agregar a pantalla de inicio")
     con QR, que funciona en cualquier celular aunque no haya credenciales de Apple o Google.
   - Se descartaron servicios de terceros (PassKit, PassSlot, etc.) porque cobran por pase o por mes.
3. **Base de datos por defecto en desarrollo y tests.** Si `DATABASE_URL` está vacío se usa SQLite, para
   poder trabajar sin Docker. En producción es PostgreSQL (Railway). `select_for_update()` funciona en
   Postgres; SQLite lo ignora, pero ahí las escrituras ya van serializadas. El test de concurrencia con
   hilos solo corre sobre Postgres.
4. **Celery en modo inline sin Redis.** Si `REDIS_URL` está vacío, las tareas corren en el mismo proceso
   (`CELERY_TASK_ALWAYS_EAGER`). Además, `apps.core.tasks_util.enqueue` encola después del commit y, si el
   broker no responde, corre la tarea inline para no romper la acción del usuario.
5. **App `apps/core`** (no estaba en la spec) para utilidades compartidas: modelo base con UUID, colores,
   códigos, correo y encolado de tareas.
6. **Íconos de sello pre-renderizados a PNG.** Los SVG en `static/stamps/` se convierten a máscaras PNG con
   `manage.py render_stamp_icons` (cairosvg, solo en desarrollo) y se versionan. En producción solo se
   necesita Pillow para generar las imágenes.
7. **Tarjeta que muestra el premio**: mientras haya un premio disponible, la cuadrícula se ve llena (8/8) y
   los sellos de más se muestran como "extra". Después de canjear se ven los sobrantes (p. ej. 2/8).
8. **Notificación de Apple con mensajes distintos**: `changeMessage` de PassKit es fijo por campo. Se usa un
   campo de reverso `ESTADO` cuyo valor es el mensaje completo y `changeMessage: "%@"`, así cada cambio
   muestra el texto correcto ("Te falta 1 sello para…", "¡Ganaste…!", "Canjeaste tu premio…").
9. **Manifest PWA por tarjeta** (`/c/<serial>/manifest.json`) en lugar de por negocio, para que el
   `start_url` abra la tarjeta del cliente. El nombre y los colores son los del negocio.
10. **Botones de Wallet**: se incluyen insignias SVG propias en `static/wallet/`. Antes del lanzamiento hay
    que reemplazarlas por las insignias oficiales en español que publican Apple y Google (ver README).
11. **Fuente de Tailwind en `assets/css/source.css`** (fuera de `static/`) para que `collectstatic` con
    manifest no falle con el `@import "tailwindcss"`. `.btn` se define con `@utility` (Tailwind v4).
12. **Commits por fase**: las fases comparten archivos (settings, URLs), así que un commit puede traer
    andamiaje de la fase siguiente. Cada commit se hace con los tests de su fase en verde.
13. **Personal (staff)** puede ver la lista y el detalle de clientes y reenviar la tarjeta (necesario para
    "buscar clientes"). Ajustar sellos, eliminar clientes, exportar CSV y forzar el cooldown son solo del dueño.
14. **Fuentes empaquetadas**: Lato (licencia OFL) en `static/fonts/` para el póster PDF y el PNG de redes.
    Así las tildes y la "ñ" se ven igual en cualquier servidor; la fuente por defecto de Pillow no las trae.
15. **`lastUpdated` de PassKit en microsegundos.** Sigue siendo un timestamp entero, pero con precisión de
    microsegundos, para no perder cambios que pasen en el mismo segundo que la última consulta del iPhone.
16. **JWT de Google incluye también la clase** (`loyaltyClasses`) además del objeto. Así, si la clase todavía
    no se ha sincronizado (por ejemplo, el worker estaba caído), Google la crea al guardar. Si ya existe, la
    ignora.
17. **Logo de Google sin logo del negocio**: Google exige `programLogo`. Si el negocio no subió logo, se
    genera un ícono con el sello y el color del programa y se publica en el storage.
18. **Mapa de calor en HTML** (tabla con celdas coloreadas) en lugar de un plugin de Chart.js: se lee mejor
    en el celular y no suma otra dependencia. La gráfica de visitas por semana sí usa Chart.js.
19. **"Primera visita"** en la gráfica semanal = evento `stamp` cuya fecha coincide con `Member.first_visit_at`,
    que el servicio de sellos fija con el mismo timestamp del evento.
20. **Hosting casi gratis** (pedido del dueño): Render Free (web, Docker) + Neon Free (Postgres) + Gmail SMTP +
    cron-job.org. Sin Redis ni worker: las tareas corren inline. Los archivos (logos, imágenes de sellos)
    se guardan en Postgres con `apps.core.storage.DatabaseStorage` y se sirven en `/media/`, porque el plan
    gratis no tiene disco persistente y así no hace falta un bucket. El vencimiento de premios corre con
    `/cron/?key=CRON_SECRET`. Railway queda como alternativa de pago.
21. **Una tarjeta por persona y negocio**: la inscripción deduplica por correo dentro del programa. Apple
    usa el `serialNumber` y Google el `objectId` del miembro, así que volver a agregarla reemplaza la misma
    tarjeta en el Wallet en vez de duplicarla.
22. **Apple Wallet vía WalletWallet** cuando no hay certificado propio (pedido del dueño para uso personal).
    El botón crea la tarjeta una sola vez (se guarda `walletwallet_serial`) y redirige a su página de
    instalación. Cada cambio de sellos hace `PUT` y el campo `notification` lleva el mensaje para la pantalla
    de bloqueo. En el plan gratis se manda el `colorPreset` más parecido al color del programa. Si se
    configura el certificado propio (`APPLE_*`), tiene prioridad.
23. **Venta a varios negocios en un solo deploy**: registro con `SIGNUP_CODE` opcional y suspensión por
    `Business.is_active` (pantalla "pausado", API bloqueada e inscripción oculta) desde el admin.
24. **Sin registro público** (`PUBLIC_SIGNUP=False` por defecto): la página de inicio capta solicitudes de demo
    (`Lead`) y el dueño de la plataforma crea cada cuenta en `/plataforma/` después del pago. El dueño del
    negocio recibe un enlace de "crear contraseña", en vez de una contraseña por correo.
25. **Landing con capturas reales** de la app (`static/img/screens/`, en WebP) e ilustraciones HTML de Apple
    Wallet y Google Wallet animadas. Se rotulan como ilustraciones porque no hay credenciales reales todavía.
26. **Logos optimizados** a un máximo de 800 px en PNG al subirlos, para no inflar la base de datos.
27. **El dueño de la plataforma crea las contraseñas** de los negocios en `/plataforma/` (pedido explícito).
    Se muestran una sola vez para copiarlas, el usuario queda con `must_change_password` y ve un aviso hasta
    que la cambie en `/cuenta/contrasena/`. El enlace de WhatsApp no incluye la contraseña en la URL; se copia
    el mensaje completo al portapapeles.
28. **Cobro manual**: `Business.monthly_price`, `paid_until` y el modelo `Payment`. "Registrar pago" extiende
    el período desde hoy o desde la fecha pagada (la que sea mayor) y reactiva el negocio. No hay suspensión
    automática: el panel marca "vencido" y tú decides.
29. **Panel de administración separado** (`templates/platform/base.html`): menú lateral propio y, en celular,
    pestañas abajo. El administrador entra directo ahí al iniciar sesión. Allí "clientes" son los negocios
    suscritos; no se muestran los clientes finales ni los sellos.
30. **Cobro mensual, versión 1 (manual)**: el dueño ve "Mi plan" (estado, historial y botón de pago con
    `PAYMENT_LINK_URL` e instrucciones en `PAYMENT_INSTRUCTIONS`), además de un aviso cuando vence. El
    administrador registra el pago y puede recordar por WhatsApp. Cobro automático con tarjeta (Mercado Pago o
    Wompi) queda para una siguiente versión.
31. **Planes**: Mensual ($59.900) y Anual ($599.000). Promo de lanzamiento hasta `PROMO_END` (30 de noviembre de
    2026): 2 primeros meses a $40.000. Al crear un cliente con $40.000, la app programa el cambio a $59.900
    (`price_after`, `price_change_on`), que se aplica al registrar el primer pago desde esa fecha. Se quitaron
    Fundadores y Pro (Apple Wallet queda para después).
32. **Correo por API (Brevo) en vez de SMTP**: Render gratis bloquea los puertos SMTP salientes ("Network is
    unreachable"), así que Gmail SMTP no funciona ahí. Si existe `BREVO_API_KEY` se usa Brevo (plan gratis de
    300 correos al día) mediante django-anymail.
33. **Tareas en segundo plano sin worker**: sin Redis, `enqueue` ejecuta las tareas (correos, push de Apple,
    Google Wallet) en un hilo después de responder, para que el usuario nunca espere. En los tests se ejecutan
    en línea (`ENQUEUE_IN_THREAD=False`).
34. **Anti-abuso en la inscripción**: celular obligatorio y una tarjeta por persona y negocio (deduplicación por
    correo **o** celular). El celular recuerda su tarjeta con una cookie firmada (`vc_<negocio>`, 2 años): al
    volver a escanear el QR muestra "Ya tienes tu tarjeta" (con opción "Inscribir a otra persona"). Los
    sellos de bienvenida quedan pendientes (`welcome_pending`) y se acreditan en la primera visita escaneada
    por el personal, así crear cuentas falsas no da ningún beneficio.
35. **Recuperar tarjeta**: `/u/<negocio>/recuperar/` reenvía el enlace al correo registrado buscando por correo
    o celular; la respuesta es siempre la misma (no revela si alguien está inscrito). Límite de 5 por hora por IP.
36. **Miembros entran directo a su tarjeta**: si el celular ya tiene la cookie de la tarjeta, el QR redirige a
    la tarjeta. Si alguien se inscribe con un correo o celular existente, se abre su tarjeta en vez de crear
    otra. "¿Ya eres parte del club?" abre la tarjeta solo con el celular (`/u/<negocio>/entrar/`, límite de 10
    por hora por IP). Decisión del dueño: priorizar la comodidad. Quien conozca el celular de alguien podría
    abrir su tarjeta, pero los sellos y canjes los hace el cajero en persona y el canje muestra el nombre.

## 36. Fondo de tarjeta personalizable
`LoyaltyProgram.pattern` (pepitas, liso, cuadrícula, rayas, ondas, íconos del sello). Una sola fuente
(`apps/programs/patterns.py`) genera CSS para la web/póster y dibujo Pillow para imágenes.

## 37. "Ya soy del club" con PRG
El POST de entrar por celular valida formato y redirige a la inscripción con el error en sesión
(evita que el formulario de inscripción quede apuntando a /entrar/).

## 38. Wallets ocultas hasta aprobación (WALLETS_VISIBLE)
Apple (WalletWallet) y Google pidieron revisar el uso antes de autorizar. `WALLETS_VISIBLE=False` (por
defecto) oculta botones, pestañas del editor, sección de la landing y menciones en textos y pósteres.
El backend sigue intacto. Para reactivar: poner `WALLETS_VISIBLE=True` en Render, sin tocar código.

## 2026-11-24 — Pagos en línea con Wompi
- Pasarela: **Wompi** (Bancolombia): Nequi, PSE, tarjetas y Bancolombia, sin mensualidad. Web Checkout con
  firma de integridad (sin SDK) y webhook `transaction.updated` verificado con el secreto de eventos.
- Cobro mes a mes (el dueño paga desde «Mi plan»), sin cobro recurrente automático a tarjeta por ahora.
- La referencia lleva el id del negocio (`vuelvo-<uuid hex>-<timestamp>`); `Payment.external_id` (único) guarda
  el id de la transacción para que reintentos del webhook y el regreso del checkout no dupliquen meses.
- Solo se aplica una transacción APPROVED en COP por un valor ≥ al precio vigente del negocio.
- El dueño puede pagar aunque la cuenta esté suspendida. Sin llaves, todo queda apagado y se usan los pagos manuales.

## 2026-11-24 — IP real del cliente detrás de Render
- En Render, gunicorn ve `REMOTE_ADDR=127.0.0.1` para todos: los límites por IP (login, inscripción,
  recuperación, demo) eran un solo contador global, fácil de agotar para tumbar el registro.
- `RealClientIPMiddleware` toma `CF-Connecting-IP` (Render está detrás de Cloudflare, que lo sobrescribe) y,
  si falta, la 3.ª entrada desde la derecha de `X-Forwarded-For`. Configurable con `CLIENT_IP_HEADER` y
  `TRUSTED_PROXY_HOPS`. Verificado contra producción.

## 2026-11-24 — Estilo del panel admin (prueba antes de llevarlo al panel de negocios)
- Lenguaje visual tipo shadcn/v0 (superficies blancas con borde fino, radios de 8–12 px, tipografía Geist,
  números tabulares, íconos de línea Lucide en SVG, tablas densas, insignias con punto de color) para que
  se vea como producto y no como plantilla generada: sin emojis en la navegación, sin degradados ni ruido.
- Se queda en plantillas Django + Tailwind + Alpine (sin React): el panel no necesita estado de cliente
  complejo y así no se agrega un build de JS ni otra pieza que mantener en Render. Clases `adm-*` en
  `assets/css/source.css`, solo bajo `/plataforma/`; el panel de negocios no cambia.
- Gráfica «Cobrado por mes» (6 meses) renderizada en el servidor, sin librería de gráficas.

## 2026-11-24 — El estilo del admin pasa al panel de negocios, con la paleta de Vuelvo
- Mismo sistema (Geist, bordes finos, radios de 8–12 px, íconos de línea Lucide, sin emojis), con la paleta
  de marca: barra lateral verde profundo (#062e27) con indicador dorado, fondo marfil (#f6f5ef) y tarjetas blancas.
- Se aplica con la clase `biz-body` en `app_base.html`, que re-estiliza los componentes compartidos
  (`.card`, `.btn-*`, `.input`, `.chip`) solo dentro del panel; las páginas públicas y la tarjeta del cliente no cambian.
- En celular se mantiene la barra inferior con el botón central de Escanear (ahora verde con ícono dorado).
- El ícono compartido vive en `templates/partials/icon.html`.

## 2026-11-24 — Inscripción y tarjeta del cliente con el mismo sistema
- Las páginas del cliente (inscripción, bienvenida, tarjeta, recuperar) usan `biz-body`: fondo marfil, Geist,
  superficies blancas con borde fino, íconos de línea y sin emojis. La tarjeta y el encabezado conservan el color
  y el patrón de cada negocio, que es su marca.
- Se quitaron los sellos flotantes y los brillos difuminados del encabezado y la tarjeta; quedan un reflejo
  diagonal suave, una línea dorada y sombras más cortas.
- La fuente Geist se carga una vez en `base.html`.

## 2026-11-24 — Endurecimiento de acceso
- Recuperar contraseña: máximo 5 solicitudes por hora por IP y 3 por correo (evita llenar buzones ajenos y
  gastar la cuota diaria de Brevo). No revela si el correo existe.
- Enlaces de recuperación válidos por 2 horas (`PASSWORD_RESET_TIMEOUT`), no 3 días.
- Login: además de 30 intentos por hora por IP, 10 por cuenta, para frenar ataques desde muchas IPs.

## 2026-11-24 — Recordatorios de pago por correo
- `send_payment_reminders()` envía al dueño un correo 1–5 días antes de que venza su plan y otro 1–5 días
  después de vencido (con la fecha en que se pausaría, según los términos). Corre en `/cron/` y en Celery beat.
- `PaymentReminder` (único por negocio, tipo y periodo) garantiza un solo correo de cada tipo por periodo,
  aunque el cron corra varias veces; si el envío falla, se reintenta en la siguiente corrida.
- No se envía a negocios gratis, suspendidos o sin pagos registrados.
- El enlace de bienvenida para dueños nuevos usa su propio generador de tokens (3 días); "olvidé mi
  contraseña" sigue en 2 horas.

## 2026-11-25 — Google Wallet visible antes que Apple (GOOGLE_WALLET_VISIBLE)
- Google aprobó el acceso de publicación; Apple sigue pendiente. `GOOGLE_WALLET_VISIBLE=True` muestra solo el
  botón de Google Wallet (tarjeta, pantalla de alta, correo y pestaña "Google" del editor).
- La landing, el póster y los textos de venta siguen dependiendo de `WALLETS_VISIBLE`, porque mencionan Apple.
- Por defecto `GOOGLE_WALLET_VISIBLE` toma el valor de `WALLETS_VISIBLE`; sin cambiar variables nada cambia.

## 2026-11-25 — Patrón de la tarjeta en la franja de sellos de los Wallets
- La franja de sellos (Apple `strip.png`, Google `heroImage`, WalletWallet Pro) se dibuja sobre el mismo
  patrón que la tarjeta web (pepitas, cuadrícula, rayas, ondas, íconos), con la misma opacidad y escala.
- Los círculos vacíos llevan relleno del color del panel para que el patrón no los vuelva ilegibles.
- La clave de la imagen pasa a `v3` e incluye el patrón: las tarjetas viejas se actualizan con el siguiente
  sello, al guardar el editor o con "Sincronizar Google Wallet" en /plataforma/.

## 2026-11-25 — Sentry y respaldos dos veces al día
- Sentry (plan gratis Developer) solo se activa si existe `SENTRY_DSN`. `send_default_pii=False` y sin trazas
  de rendimiento (`SENTRY_TRACES_SAMPLE_RATE=0`) para no mandar datos de clientes ni gastar cuota.
- El respaldo de Neon en GitHub Actions corre a las 03:17 y 15:17 (Colombia): GitHub se salta horarios
  programados cuando está cargado y entre el 20 y el 24 de noviembre faltaron días. Se guardan 30 días.

## 2026-12-01 — Dominio propio vuelvoclub.com
- `vuelvo.com`, `.co`, `.app` y `vuelvoapp.com` estaban tomados; se compró `vuelvoclub.com` en Cloudflare
  Registrar (precio de costo, renueva igual).
- Render sirve `vuelvoclub.com` (y redirige `www` a la raíz). En Render: `SITE_URL=https://vuelvoclub.com`,
  `ALLOWED_HOSTS` y `CSRF_TRUSTED_ORIGINS` con ambos nombres.
- `CanonicalHostMiddleware`: con `SITE_URL` en otro host, toda visita a `*.onrender.com` va al dominio con
  301 (308 si no es GET/HEAD, para que un POST siga siendo POST). `/health/` y `/cron/` quedan exentos.
- Registros DNS primero en "solo DNS" para que Render emitiera el certificado; luego proxy de Cloudflare
  activo con SSL *Full (strict)* (Flexible causaría bucle de redirección con `SECURE_SSL_REDIRECT`),
  *Always Use HTTPS* y TLS mínimo 1.2. *Bot Fight Mode* apagado: en el plan gratis no se puede exceptuar
  rutas y bloquearía los webhooks de Wompi y el cron.

## 2026-12-01 — Plan anual
- `Business.billing_months` (1 = mensual, 12 = anual). `monthly_price` se mantiene como nombre de columna pero
  ahora es "valor del plan": lo que se cobra cada periodo (un mes o un año).
- `register_payment` extiende `paid_until` por el periodo del negocio si no se indica `months`, así un pago
  de Wompi en un plan anual cubre 12 meses. La promo de noviembre solo aplica a planes mensuales.
- El "ingreso mensual" (MRR) cuenta los planes anuales como valor ÷ 12. Textos al dueño dicen "anualidad".
- Botón rápido sugerido: anual $599.000 (10 meses de $59.900, "2 meses gratis"); el valor es editable.

## 2026-12-01 — Control de pagos en el panel
- `Business.plan_started_on` ("cliente desde"): se fija al crear el cliente o con el primer pago y se puede
  editar en "Datos de cobro". Migración: primer pago o fecha de registro.
- `Payment.paid_on` (fecha real del pago, editable, no futura) y `Payment.method` (Nequi, Daviplata,
  Bancolombia, transferencia, efectivo, Wompi, otro). "Cobrado por mes" usa `paid_on`, no la fecha de registro.
- Resumen: agenda de cobros a 30 días con valor esperado. Clientes: cliente desde, plan, próximo cobro y total
  pagado. Pagos: filtros por negocio, mes y medio con total filtrado.
- Exportación CSV (`;` y BOM UTF-8 para Excel en español). Celdas que empiezan con `= + - @` llevan `'`
  delante para evitar inyección de fórmulas con nombres escritos por clientes.

## 2026-12-01 — Editar y anular pagos
- Los pagos no se borran: se **anulan** (`voided_at`, `voided_by`, `void_reason` obligatorio). Un pago anulado
  queda tachado en los historiales, no suma en lo cobrado, la gráfica ni el total pagado, y en el CSV sale
  como "Anulado: motivo".
- Al anular, "pagado hasta" vuelve al mayor "cubre hasta" de los pagos válidos. Si había pagos posteriores
  (sus fechas se sumaron sobre el anulado) se avisa para revisarlo a mano: "Pagado hasta" ahora es editable en
  "Datos de cobro" (en blanco = no se toca).
- Editar: valor, fecha, medio, "cubre hasta" y nota. Si es el pago más reciente, "pagado hasta" lo sigue.
  Los pagos de Wompi no se editan (son transacciones reales); solo se pueden anular, p. ej. por devolución.
