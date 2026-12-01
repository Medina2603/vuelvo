"""Base settings shared by every environment. Configuration comes only from env vars."""

import base64
from pathlib import Path

import environ

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
environ.Env.read_env(BASE_DIR / ".env", overwrite=False)

SECRET_KEY = env("SECRET_KEY", default="dev-insecure-change-me")
DEBUG = env.bool("DEBUG", default=False)
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])
# Render sets these automatically, so a free *.onrender.com deploy needs no extra config.
RENDER_HOST = env("RENDER_EXTERNAL_HOSTNAME", default="")
if RENDER_HOST:
    ALLOWED_HOSTS.append(RENDER_HOST)
    CSRF_TRUSTED_ORIGINS.append(f"https://{RENDER_HOST}")
SITE_URL = (
    env("SITE_URL", default="") or env("RENDER_EXTERNAL_URL", default="") or "http://localhost:8000"
).rstrip("/")
# Once SITE_URL points at our own domain, visits to the old *.onrender.com address are
# redirected there (health checks and cron keep working on both).
_SITE_HOST = SITE_URL.split("://", 1)[-1].split("/", 1)[0]
CANONICAL_REDIRECT_HOSTS = [RENDER_HOST] if RENDER_HOST and _SITE_HOST != RENDER_HOST else []
# Secret for /cron/?key=... (periodic jobs on hosts without a Celery worker).
CRON_SECRET = env("CRON_SECRET", default="")
APP_NAME = env("APP_NAME", default="Vuelvo")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    "rest_framework",
    "django_htmx",
    "django_tailwind_cli",
    "anymail",
    "apps.core",
    "apps.accounts",
    "apps.businesses",
    "apps.programs",
    "apps.members",
    "apps.stamps",
    "apps.wallet_apple",
    "apps.wallet_google",
    "apps.analytics",
    "apps.public",
]

MIDDLEWARE = [
    "apps.core.middleware.RealClientIPMiddleware",
    "apps.core.middleware.CanonicalHostMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "apps.core.middleware.SecurityHeadersMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "django_htmx.middleware.HtmxMiddleware",
    "apps.businesses.middleware.CurrentBusinessMiddleware",
    "django_ratelimit.middleware.RatelimitMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.businesses.context_processors.business",
                "apps.public.context_processors.platform",
            ],
        },
    },
]

DATABASES = {"default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}")}
DATABASES["default"]["ATOMIC_REQUESTS"] = False
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_USER_MODEL = "accounts.User"
AUTHENTICATION_BACKENDS = ["django.contrib.auth.backends.ModelBackend"]
LOGIN_URL = "accounts:login"
LOGIN_REDIRECT_URL = "dashboard:home"
LOGOUT_REDIRECT_URL = "public:landing"
# Reset links work for 2 hours (Django default is 3 days).
PASSWORD_RESET_TIMEOUT = 60 * 60 * 2
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

LANGUAGE_CODE = "es-co"
LANGUAGES = [("es", "Español")]
TIME_ZONE = "America/Bogota"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "/media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT", default="") or BASE_DIR / "media")
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

TAILWIND_CLI_SRC_CSS = "assets/css/source.css"
TAILWIND_CLI_DIST_CSS = "css/tailwind.css"

# Cache / Redis / Celery
REDIS_URL = env("REDIS_URL", default="")
if REDIS_URL:
    CACHES = {
        "default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}
    }
else:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CELERY_BROKER_URL = REDIS_URL or "memory://"
CELERY_RESULT_BACKEND = None
CELERY_TASK_ALWAYS_EAGER = env.bool("CELERY_TASK_ALWAYS_EAGER", default=not REDIS_URL)
CELERY_TASK_EAGER_PROPAGATES = False
CELERY_TASK_IGNORE_RESULT = True
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    "expire-rewards-daily": {
        "task": "apps.stamps.tasks.expire_rewards_task",
        "schedule": 60 * 60 * 6,  # every 6 hours
    },
    "payment-reminders": {
        "task": "apps.businesses.tasks.payment_reminders_task",
        "schedule": 60 * 60 * 6,  # each reminder is sent once; this only retries
    },
}

RATELIMIT_ENABLE = env.bool("RATELIMIT_ENABLE", default=True)
# Real client IP behind the host's proxy (rate limits are per IP). On Render, gunicorn sees
# 127.0.0.1 for everyone; Render's edge is Cloudflare, which sets CF-Connecting-IP to the
# real client and overwrites any value the client sends. X-Forwarded-For there looks like
# "<client-supplied...>, client, cloudflare, render" -> 3 trusted hops as a fallback.
# Locally (no proxy) both stay off.
CLIENT_IP_HEADER = env("CLIENT_IP_HEADER", default="CF-Connecting-IP" if RENDER_HOST else "")
TRUSTED_PROXY_HOPS = env.int("TRUSTED_PROXY_HOPS", default=3 if RENDER_HOST else 0)
CSRF_FAILURE_VIEW = "apps.public.views.csrf_failure"
RATELIMIT_VIEW = "apps.public.views.ratelimited"

# Email
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Vuelvo <hola@vuelvo.local>")
EMAIL_BACKEND = env("EMAIL_BACKEND", default="django.core.mail.backends.console.EmailBackend")
# Plain SMTP (e.g. Gmail with an app password: smtp.gmail.com, 587, TLS). Free, no domain needed.
EMAIL_HOST = env("EMAIL_HOST", default="localhost")
EMAIL_PORT = env.int("EMAIL_PORT", default=587)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=True)
EMAIL_TIMEOUT = 8
# Render's free plan blocks outbound SMTP. Use an HTTPS email API instead, e.g. Brevo (free,
# 300 emails/day): EMAIL_BACKEND=anymail.backends.brevo.EmailBackend + BREVO_API_KEY.
if env("BREVO_API_KEY", default=""):
    # A Brevo key wins over SMTP: free hosts like Render block outbound SMTP ports.
    EMAIL_BACKEND = "anymail.backends.brevo.EmailBackend"
ANYMAIL = {
    "RESEND_API_KEY": env("RESEND_API_KEY", default=""),
    "POSTMARK_SERVER_TOKEN": env("POSTMARK_SERVER_TOKEN", default=""),
    "BREVO_API_KEY": env("BREVO_API_KEY", default=""),
}

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}


def _read_secret(path_var: str, b64_var: str) -> bytes | None:
    """Read a credential from a file path or from a base64 env var (Railway)."""
    b64 = env(b64_var, default="")
    if b64:
        return base64.b64decode(b64)
    path = env(path_var, default="")
    if path and Path(path).exists():
        return Path(path).read_bytes()
    return None


# Apple Wallet
APPLE_PASS_TYPE_ID = env("APPLE_PASS_TYPE_ID", default="")
APPLE_TEAM_ID = env("APPLE_TEAM_ID", default="")
APPLE_PASS_CERT = _read_secret("APPLE_PASS_CERT_PATH", "APPLE_PASS_CERT_B64")
APPLE_PASS_KEY = _read_secret("APPLE_PASS_KEY_PATH", "APPLE_PASS_KEY_B64")
APPLE_WWDR_CERT = _read_secret("APPLE_WWDR_CERT_PATH", "APPLE_WWDR_CERT_B64")
APPLE_PASS_KEY_PASSWORD = env("APPLE_PASS_KEY_PASSWORD", default="") or None
APPLE_WALLET_ENABLED = all(
    [APPLE_PASS_TYPE_ID, APPLE_TEAM_ID, APPLE_PASS_CERT, APPLE_PASS_KEY, APPLE_WWDR_CERT]
)
APPLE_APNS_URL = "https://api.push.apple.com"

# Apple Wallet through WalletWallet (signs passes with its own certificate: no Apple Developer
# account). The free plan is for personal/non-commercial use and has no custom colors or logos;
# set WALLETWALLET_PRO=True on a paid plan to send colors, logo and the stamp image.
WALLETWALLET_API_KEY = env("WALLETWALLET_API_KEY", default="")
WALLETWALLET_API = env("WALLETWALLET_API", default="https://api.walletwallet.dev")
WALLETWALLET_PRO = env.bool("WALLETWALLET_PRO", default=False)
WALLETWALLET_ENABLED = bool(WALLETWALLET_API_KEY) and not APPLE_WALLET_ENABLED

# Who can create a business:
# - PUBLIC_SIGNUP=False (default): nobody signs up alone. You create each client from /plataforma/
#   after they pay; the landing page collects demo/meeting requests instead.
# - PUBLIC_SIGNUP=True: open sign-up, optionally gated by SIGNUP_CODE.
PUBLIC_SIGNUP = env.bool("PUBLIC_SIGNUP", default=False)
SIGNUP_CODE = env("SIGNUP_CODE", default="")
# Sales contact shown on the landing page and notified on each demo request.
CONTACT_EMAIL = env("CONTACT_EMAIL", default="")
CONTACT_WHATSAPP = env(
    "CONTACT_WHATSAPP", default=""
)  # digits with country code, e.g. 573001234567
BOOKING_URL = env("BOOKING_URL", default="")
# Monthly subscription payments (manual for now): a payment link (Bold / Wompi / Mercado Pago)
# and/or instructions (Nequi, Bre-B key, bank account) shown to business owners in "Mi plan".
PAYMENT_LINK_URL = env("PAYMENT_LINK_URL", default="")
# Launch promo shown on the landing page until this date (inclusive). Empty = no promo.
_promo_end = env("PROMO_END", default="2026-11-30").strip()
PROMO_END = __import__("datetime").date.fromisoformat(_promo_end) if _promo_end else None
PAYMENT_INSTRUCTIONS = env("PAYMENT_INSTRUCTIONS", default="")
# Wompi (Bancolombia) checkout: owners pay from "Mi plan" and the plan renews by itself.
# Keys: Wompi dashboard -> Desarrolladores. pub_test_/test_ keys use the sandbox.
WOMPI_PUBLIC_KEY = env("WOMPI_PUBLIC_KEY", default="")
WOMPI_INTEGRITY_SECRET = env("WOMPI_INTEGRITY_SECRET", default="")
WOMPI_EVENTS_SECRET = env("WOMPI_EVENTS_SECRET", default="")
WOMPI_ENABLED = bool(WOMPI_PUBLIC_KEY and WOMPI_INTEGRITY_SECRET)
# Platform admin created on startup by `manage.py ensure_admin` (see Dockerfile).
ADMIN_EMAIL = env("ADMIN_EMAIL", default="")
# Data controller (Ley 1581 de 2012) shown in the privacy policy.
PRIVACY_OWNER = env("PRIVACY_OWNER", default="Vuelvo")
PRIVACY_OWNER_ID = env("PRIVACY_OWNER_ID", default="")  # cédula o NIT
PRIVACY_EMAIL = env("PRIVACY_EMAIL", default="")
PRIVACY_PHONE = env("PRIVACY_PHONE", default="")
PRIVACY_CITY = env(
    "PRIVACY_CITY", default="Colombia"
)  # optional Calendly / Google Calendar booking page

# Google Wallet
GOOGLE_WALLET_ISSUER_ID = env("GOOGLE_WALLET_ISSUER_ID", default="")
GOOGLE_WALLET_SA_JSON = _read_secret("GOOGLE_WALLET_SA_JSON_PATH", "GOOGLE_WALLET_SA_JSON_B64")
GOOGLE_WALLET_ENABLED = bool(GOOGLE_WALLET_ISSUER_ID and GOOGLE_WALLET_SA_JSON)
GOOGLE_WALLET_API = "https://walletobjects.googleapis.com/walletobjects/v1"
# Hide every Apple/Google Wallet button and mention in the UI until the providers approve us.
WALLETS_VISIBLE = env.bool("WALLETS_VISIBLE", default=False)
# Show only the Google Wallet button (card, join, emails, editor) while Apple is pending.
# Marketing copy (landing, poster) still follows WALLETS_VISIBLE.
GOOGLE_WALLET_VISIBLE = env.bool("GOOGLE_WALLET_VISIBLE", default=WALLETS_VISIBLE)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {
        "django.db.backends": {"level": "WARNING"},
        "weasyprint": {"level": "WARNING"},
        "fontTools": {"level": "WARNING"},
    },
}
