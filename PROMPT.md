Vas a construir desde cero **SelloClub**, un SaaS multi-negocio de tarjetas de lealtad digitales por sellos
para cualquier tipo de local, donde cada negocio define su meta de sellos y la recompensa que entrega,
y sus clientes guardan la tarjeta en Apple Wallet, Google Wallet o en la web.

Antes de escribir código:
1. Lee completos `CLAUDE.md` y `docs/SPEC.md`. Son la fuente de verdad.
2. Crea `docs/PROGRESS.md` con la lista de fases de SPEC §12 como checklist, y `docs/DECISIONES.md` vacío.
3. Inicializa git si no existe.

Después, implementa **todas las fases de SPEC §12 en orden (0 a 9), sin detenerte a preguntarme**:
- Al terminar cada fase: `make lint` y `make test` en verde, marca la fase en `docs/PROGRESS.md`,
  y haz commit `feat(fase-N): <resumen>`.
- Si una decisión no está en la spec, elige la opción más simple y robusta, anótala en `docs/DECISIONES.md` y continúa.
- Si algo necesita credenciales reales (Apple, Google, correo), impleméntalo completo, pruébalo con mocks o
  certificados de prueba generados dentro de los tests, y deja la app funcionando con esa integración
  deshabilitada y un aviso claro. Nunca dejes código a medias ni TODOs sin resolver.
- Respeta siempre el aislamiento entre negocios y escribe tests de acceso cruzado.
- Toda la interfaz en español (Colombia), mobile-first, con un diseño propio, limpio y cálido.

Al final:
- Corre `python manage.py seed_demo` y verifica que el dashboard de "Panadería Sol" muestre datos.
- Revisa que el README explique: instalación local, cómo sacar credenciales de Apple y Google (SPEC Apéndice A),
  variables de entorno y despliegue en Railway (web + worker + Postgres + Redis).
- Dame un resumen de lo construido, las decisiones tomadas y lo que yo debo hacer manualmente
  (credenciales, dominio, deploy).
