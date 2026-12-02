# Pendientes — Vuelvo

Actualizado: 2026-12-01.

## Esta semana (gratis)
- [ ] **Render → Environment:** `PRIVACY_OWNER`, `PRIVACY_OWNER_ID`, `PRIVACY_CITY` (responsable legal en política y términos).
- [ ] **UptimeRobot:** monitor HTTP a `https://vuelvoclub.com/health/` cada 5 min (alerta de caída y evita que Render la duerma).
- [ ] **cron-job.org:** `https://vuelvoclub.com/cron/?key=<CRON_SECRET>` cada 6 h. **Necesario:** vence premios y envía los recordatorios de pago.
- [ ] **Sentry**: código listo; falta crear la cuenta gratis y poner `SENTRY_DSN` en Render.
- [ ] **Promo:** decidir si se extiende `PROMO_END` (vence 2026-11-30).

## Con fondos (próxima semana)
1. [x] **Dominio:** `vuelvoclub.com` (Cloudflare Registrar, renueva 2027-12-01). Render sirve el dominio,
   `www` y `vuelvo.onrender.com` redirigen a él (los QR impresos siguen funcionando).
2. [x] **Proxy de Cloudflare** activo (nube naranja en `@` y `www`), SSL *Full (strict)*, *Always Use HTTPS*,
   TLS mínimo 1.2. Sin *Bot Fight Mode*: bloquearía webhooks de Wompi/Google y cron-job.org.
3. [ ] **Render Starter** (7 USD/mes): sin suspensión por inactividad y más memoria.
4. [ ] **Apple Developer Program** (99 USD/año).

## Esperando a terceros
- [ ] **Google Wallet:** solicitud de publicación en revisión (cuenta shipsmart61, emisor 3388000000023231301).
- [ ] **Wompi:** sacar RUT (persona natural) → cuenta Wompi → llaves `WOMPI_*` en Render → URL de eventos
  `https://vuelvoclub.com/pagos/wompi/eventos/`. El código ya está listo.

## Desarrollo
- [x] Correos de recordatorio de pago (5 días antes y al día siguiente de vencer), vía `/cron/`.
- [x] Rediseño del panel admin `/plataforma/` (en evaluación).
- [x] Rediseño del panel de negocios con la paleta de Vuelvo (en evaluación).
- [x] Google Wallet visible con `GOOGLE_WALLET_VISIBLE=True` (2026-11-25).
- [ ] Mostrar todas las wallets (`WALLETS_VISIBLE=True`) cuando haya Apple Developer.

## Hecho el 2026-11-24
- Backup diario (30 días), términos para negocios, código de Wompi, límites por IP real detrás de Render,
  encabezado `Permissions-Policy`.
