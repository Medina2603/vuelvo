from celery import shared_task
from django.conf import settings

from apps.core.mail import send_templated


@shared_task
def send_card_email(member_id: str):
    from .models import Member

    member = Member.objects.select_related("business", "program").filter(pk=member_id).first()
    if member is None or not member.is_active:
        return False
    from .wallet_links import wallet_links

    ctx = {"member": member, "card_url": member.card_url(), **wallet_links(member)}
    ctx["APPLE_WALLET_ENABLED"] = settings.APPLE_WALLET_ENABLED
    ctx["GOOGLE_WALLET_ENABLED"] = settings.GOOGLE_WALLET_ENABLED
    return send_templated(
        f"Tu tarjeta de {member.business.name}",
        "member_card",
        ctx,
        [member.email],
    )
