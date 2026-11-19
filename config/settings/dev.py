from .base import *  # noqa: F403

DEBUG = True
ALLOWED_HOSTS = ["*"]
# Allow same-origin iframes in development (used for responsive QA checks).
X_FRAME_OPTIONS = "SAMEORIGIN"
