from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.db import transaction
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from apps.accounts.models import User
from apps.businesses.services import create_business
from apps.core.mail import send_templated

from .models import Lead


def notify_new_lead(lead: Lead) -> None:
    if settings.CONTACT_EMAIL:
        send_templated(
            f"Nueva solicitud de demo: {lead.business_name}",
            "new_lead",
            {"lead": lead, "admin_url": settings.SITE_URL + "/plataforma/"},
            [settings.CONTACT_EMAIL],
        )


def password_setup_url(user: User) -> str:
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    token = default_token_generator.make_token(user)
    return settings.SITE_URL + reverse("accounts:password_reset_confirm", args=[uid, token])


@transaction.atomic
def create_client(*, owner_name, owner_email, business_name, category, city="", lead=None):
    """Create (or reuse) the owner's user and a new business for them. Returns (business, url).

    The owner gets an email with a link to choose their password; the same link is returned so
    you can also send it by WhatsApp.
    """
    email = owner_email.strip().lower()
    user = User.objects.filter(email__iexact=email).first()
    if user is None:
        user = User.objects.create_user(email, None, first_name=owner_name)
    business = create_business(user, name=business_name, category=category, city=city)
    url = password_setup_url(user)
    send_templated(
        f"Tu club {business.name} ya está listo",
        "client_welcome",
        {"user": user, "business": business, "url": url},
        [user.email],
    )
    if lead:
        Lead.objects.filter(pk=lead).update(status="cliente")
    return business, url
