"""'Mi plan' page for business owners: subscription status and how to pay."""

from urllib.parse import quote

from django.conf import settings
from django.shortcuts import render

from .permissions import owner_required


def paid_text(business) -> str:
    return (
        f"Hola! Ya pagué la mensualidad de {settings.APP_NAME} para {business.name}"
        f" (${business.monthly_price:,}).".replace(",", ".")
    )


def whatsapp_paid_url(business) -> str:
    return f"https://wa.me/{settings.CONTACT_WHATSAPP}?text={quote(paid_text(business))}"


def pay_text(business) -> str:
    return (
        f"Hola! Quiero pagar la mensualidad de {settings.APP_NAME} para {business.name}"
        f" (${business.monthly_price:,}). ¿Me envían el link de pago?".replace(",", ".")
    )


def whatsapp_pay_url(business) -> str:
    return f"https://wa.me/{settings.CONTACT_WHATSAPP}?text={quote(pay_text(business))}"


def pay_context(business) -> dict:
    on = bool(settings.CONTACT_WHATSAPP)
    return {
        "payment_link": settings.PAYMENT_LINK_URL,
        "payment_instructions": settings.PAYMENT_INSTRUCTIONS,
        "whatsapp_paid": whatsapp_paid_url(business) if on else "",
        "whatsapp_pay": whatsapp_pay_url(business) if on else "",
        "whatsapp_paid_text": paid_text(business),
        "whatsapp_pay_text": pay_text(business),
    }


@owner_required
def plan(request):
    business = request.business
    ctx = {"b": business, "payments": business.payments.all()[:24], **pay_context(business)}
    return render(request, "businesses/plan.html", ctx)
