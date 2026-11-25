# Pendientes — Vuelvo

Actualizado: 2026-11-24.

## Esta semana (gratis)
- [ ] **Render → Environment:** `PRIVACY_OWNER`, `PRIVACY_OWNER_ID`, `PRIVACY_CITY` (responsable legal en política y términos).
- [ ] **UptimeRobot:** monitor HTTP a `https://vuelvo.onrender.com/health/` cada 5 min (alerta de caída y evita que Render la duerma).
- [ ] **cron-job.org:** `https://vuelvo.onrender.com/cron/?key=<CRON_SECRET>` cada 6 h. **Necesario:** vence premios y envía los recordatorios de pago.
- [ ] **Sentry**: código listo; falta crear la cuenta gratis y poner `SENTRY_DSN` en Render.
- [ ] **Promo:** decidir si se extiende `PROMO_END` (vence 2026-11-30).

## Con fondos (próxima semana)
1. [ ] **Dominio** (vuelvo.co / vuelvo.app).
2. [ ] **Cloudflare** delante del dominio (protección DDoS/bots, caché). Luego: `ALLOWED_HOSTS`,
   `CSRF_TRUSTED_ORIGINS`, `CLIENT_IP_HEADER=CF-Connecting-IP`, redirección desde `vuelvo.onrender.com`
   (los QR impresos siguen funcionando), URLs de Google Wallet y Wompi.
3. [ ] **Render Starter** (7 USD/mes): sin suspensión por inactividad y más memoria.
4. [ ] **Apple Developer Program** (99 USD/año).

## Esperando a terceros
- [ ] **Google Wallet:** solicitud de publicación en revisión (cuenta shipsmart61, emisor 3388000000023231301).
- [ ] **Wompi:** sacar RUT (persona natural) → cuenta Wompi → llaves `WOMPI_*` en Render → URL de eventos
  `https://<dominio>/pagos/wompi/eventos/`. El código ya está listo.

## Desarrollo
- [x] Correos de recordatorio de pago (5 días antes y al día siguiente de vencer), vía `/cron/`.
- [x] Rediseño del panel admin `/plataforma/` (en evaluación).
- [x] Rediseño del panel de negocios con la paleta de Vuelvo (en evaluación).
- [x] Google Wallet visible con `GOOGLE_WALLET_VISIBLE=True` (2026-11-25).
- [ ] Mostrar todas las wallets (`WALLETS_VISIBLE=True`) cuando haya Apple Developer.

## Hecho el 2026-11-24
- Backup diario (30 días), términos para negocios, código de Wompi, límites por IP real detrás de Render,
  encabezado `Permissions-Policy`.
