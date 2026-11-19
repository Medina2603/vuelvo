"""'Mi plan' page for business owners: subscription status and how to pay."""

from urllib.parse import quote

from django.conf import settings
from django.shortcuts import render

from .permissions import owner_required


def whatsapp_paid_url(business) -> str:
    text = (
        f"Hola! Ya pagué la mensualidad de {settings.APP_NAME} para {business.name}"
        f" (${business.monthly_price:,}).".replace(",", ".")
    )
    return f"https://wa.me/{settings.CONTACT_WHATSAPP}?text={quote(text)}"


def whatsapp_pay_url(business) -> str:
    text = (
        f"Hola! Quiero pagar la mensualidad de {settings.APP_NAME} para {business.name}"
        f" (${business.monthly_price:,}). ¿Me envían el link de pago?".replace(",", ".")
    )
    return f"https://wa.me/{settings.CONTACT_WHATSAPP}?text={quote(text)}"


@owner_required
def plan(request):
    business = request.business
    ctx = {
        "b": business,
        "payment_link": settings.PAYMENT_LINK_URL,
        "payment_instructions": settings.PAYMENT_INSTRUCTIONS,
        "whatsapp_paid": whatsapp_paid_url(business) if settings.CONTACT_WHATSAPP else "",
        "whatsapp_pay": whatsapp_pay_url(business) if settings.CONTACT_WHATSAPP else "",
        "payments": business.payments.all()[:24],
    }
    return render(request, "businesses/plan.html", ctx)
