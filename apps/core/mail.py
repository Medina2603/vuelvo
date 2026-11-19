import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.html import strip_tags

logger = logging.getLogger(__name__)


def send_templated(subject: str, template: str, context: dict, to: list[str]) -> bool:
    """Render templates/emails/<template>.html and send it. Never raises on delivery errors."""
    context = {"SITE_URL": settings.SITE_URL, "APP_NAME": settings.APP_NAME, **context}
    html = render_to_string(f"emails/{template}.html", context)
    msg = EmailMultiAlternatives(subject, strip_tags(html), settings.DEFAULT_FROM_EMAIL, to)
    msg.attach_alternative(html, "text/html")
    try:
        msg.send()
    except Exception:
        logger.exception("Email delivery failed: %s", subject)
        return False
    return True
