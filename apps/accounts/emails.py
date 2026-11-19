from django.conf import settings
from django.urls import reverse

from apps.core.mail import send_templated


def send_staff_invite(invite):
    url = settings.SITE_URL + reverse("accounts:accept_invite", args=[invite.token])
    return send_templated(
        f"Te invitaron al equipo de {invite.business.name}",
        "staff_invite",
        {"invite": invite, "url": url},
        [invite.email],
    )
