# Progreso — SelloClub

Fases de `docs/SPEC.md` §12.

- [x] **Fase 0. Base** — Django, settings por entorno, docker-compose, Makefile, Tailwind, Celery, ruff, pytest, layout base, `.env.example`
- [x] **Fase 1. Cuentas y negocio** — User por email, registro/login, Business, Membership, middleware tenant, wizard paso 1, equipo e invitaciones
- [x] **Fase 2. Programa y editor** — LoyaltyProgram, defaults por categoría, íconos SVG, editor con vista previa en vivo, generador de cuadrícula
- [x] **Fase 3. Inscripción y tarjeta web** — `/u/<slug>/`, Member, consentimiento, deduplicación, correo, tarjeta web PWA con QR
- [x] **Fase 4. Escáner y sellos** — services atómicos, cooldown, canje, escáner con cámara, búsqueda, clientes, ajuste manual, CSV
- [x] **Fase 5. Apple Wallet** — builder .pkpass, imágenes, firma, web service, APNs, tareas
- [x] **Fase 6. Google Wallet** — clase, objeto, JWT de guardado, PATCH, mensajes
- [x] **Fase 7. Publicar** — póster PDF (carta, media carta, tent card), PNG redes, QR suelto
- [x] **Fase 8. Métricas** — queries + dashboard con tarjetas, gráficas, listas
- [ ] **Fase 9. Pulido y deploy** — landing, `seed_demo`, páginas de error, README, Railway, settings prod
