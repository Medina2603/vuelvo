from .base import *  # noqa: F403

DEBUG = False
SECRET_KEY = "test-secret"
SITE_URL = "https://testserver.example"
ALLOWED_HOSTS = ["*"]
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CELERY_TASK_ALWAYS_EAGER = True
ENQUEUE_IN_THREAD = False
CELERY_BROKER_URL = "memory://"
MEDIA_ROOT = BASE_DIR / ".test-media"  # noqa: F405
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
# Wallet integrations are disabled by default in tests; tests enable them explicitly.
APPLE_WALLET_ENABLED = False
GOOGLE_WALLET_ENABLED = False
WALLETWALLET_ENABLED = False
WALLETWALLET_API_KEY = ""
SIGNUP_CODE = ""
PUBLIC_SIGNUP = True
CONTACT_EMAIL = "ventas@selloclub.test"
CONTACT_WHATSAPP = "573001112233"

GOOGLE_WALLET_VISIBLE = False
WALLETS_VISIBLE = True  # wallet tests exercise the buttons; hidden-mode has its own test
