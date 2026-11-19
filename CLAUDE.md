# CLAUDE.md — SelloClub

> Nombre de trabajo: **SelloClub**. Si quieres otro nombre, cámbialo aquí y en `docs/SPEC.md` antes de empezar.

## Qué es
SaaS multi-negocio de **tarjetas de lealtad digitales por sellos** para cualquier tipo de local
(cafetería, panadería, barbería, restaurante, lavadero, gimnasio, tienda, etc.).
Cada negocio diseña su tarjeta, define **cuántos sellos** son la meta y **qué recompensa** entrega,
imprime un póster con QR, y sus clientes guardan la tarjeta en **Apple Wallet, Google Wallet o en la web**.
El personal escanea el QR del cliente para sumar sellos y canjear premios. El dueño ve métricas.

La especificación completa está en **`docs/SPEC.md`**. Léela entera antes de escribir código.

## Stack (no cambiar sin registrarlo en `docs/DECISIONES.md`)
- Python 3.12, Django 5.x (última estable), PostgreSQL, Redis
- Django REST Framework solo para endpoints JSON (escáner, Apple web service)
- Frontend: plantillas Django + **HTMX** + **Alpine.js** + **Tailwind CSS** (vía `django-tailwind-cli`)
- Celery + Redis para tareas (push Apple, sincronización Google, correos)
- Pillow (imágenes de sellos), `qrcode`, `cryptography` (firma .pkpass), `httpx[http2]` (APNs),
  `google-auth` (Google Wallet), WeasyPrint (póster PDF), `django-anymail` (correo),
  `django-storages` (S3/R2 en producción), `whitenoise`, `gunicorn`
- Tests: `pytest`, `pytest-django`, `factory_boy`
- Calidad: `ruff` (lint + format)
- Deploy objetivo: Railway (web + worker + Postgres + Redis)

## Convenciones
- Código, nombres de modelos, variables y commits en **inglés**; **toda la interfaz en español (es-CO)**.
- Apps Django dentro de `apps/`. Settings divididos en `config/settings/{base,dev,prod,test}.py`.
- Configuración solo por variables de entorno (`django-environ`). Nunca hardcodear secretos. Mantener `.env.example` al día.
- **Aislamiento entre negocios (multi-tenant) es obligatorio**: toda consulta de datos de negocio se filtra por
  `request.business`. Hay tests que lo verifican para cada vista privada.
- La lógica de negocio va en `services.py` de cada app (no en vistas ni en modelos gordos).
- Mobile-first. El escáner y la tarjeta web deben verse perfectos en un celular.
- Fechas en la zona horaria del negocio (`Business.timezone`, por defecto `America/Bogota`).
- Si faltan credenciales de Apple o Google, la app **debe seguir funcionando** (modo deshabilitado con aviso),
  nunca romperse.

## Comandos
```bash
docker compose up -d            # postgres + redis
make install                    # pip install -r requirements/dev.txt
make migrate
make run                        # runserver + tailwind watch
make worker                     # celery
make test                       # pytest
make lint                       # ruff check + ruff format --check
python manage.py seed_demo      # crea "Panadería Sol" con datos de ejemplo
```

## Forma de trabajar
- Sigue las fases de `docs/SPEC.md` §12 en orden. Al terminar cada fase: tests en verde, `ruff` limpio,
  commit `feat(fase-N): ...`, y actualiza `docs/PROGRESS.md`.
- No te detengas a preguntar: toma la decisión razonable, regístrala en `docs/DECISIONES.md` y sigue.
- Si algo requiere credenciales reales (Apple/Google/correo), implementa todo, cúbrelo con tests usando
  mocks o certificados de prueba generados en el test, y deja instrucciones en el README.
