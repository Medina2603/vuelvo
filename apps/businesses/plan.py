"""'Mi plan' page for business owners: subscription status and how to pay."""

import json
import logging
from functools import wraps
from urllib.parse import quote

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from . import wompi
from .permissions import owner_required

logger = logging.getLogger(__name__)


def paid_text(business) -> str:
    return (
        f"Hola! Ya pagué la {business.period_name} de {settings.APP_NAME} para {business.name}"
        f" (${business.monthly_price:,}).".replace(",", ".")
    )


def whatsapp_paid_url(business) -> str:
    return f"https://wa.me/{settings.CONTACT_WHATSAPP}?text={quote(paid_text(business))}"


def pay_text(business) -> str:
    return (
        f"Hola! Quiero pagar la {business.period_name} de {settings.APP_NAME} para {business.name}"
        f" (${business.monthly_price:,}). ¿Me envían el link de pago?".replace(",", ".")
    )


def whatsapp_pay_url(business) -> str:
    return f"https://wa.me/{settings.CONTACT_WHATSAPP}?text={quote(pay_text(business))}"


def pay_context(business) -> dict:
    on = bool(settings.CONTACT_WHATSAPP)
    return {
        "wompi_pay_url": reverse("businesses:pay_wompi") if wompi.enabled() else "",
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


def owner_even_if_suspended(view):
    """Owner of the current business, also when it is suspended (so they can pay)."""

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not request.business:
            return redirect("businesses:onboarding")
        if not request.membership.is_owner:
            raise PermissionDenied("Solo el dueño puede pagar el plan.")
        return view(request, *args, **kwargs)

    return wrapper


@owner_even_if_suspended
def pay_wompi(request):
    """Send the owner to Wompi's checkout for one month at the current price."""
    business = request.business
    if not wompi.enabled() or wompi.effective_price(business) <= 0:
        messages.error(request, "El pago en línea no está disponible. Usa las otras opciones.")
        return redirect("businesses:plan")
    back = request.build_absolute_uri(reverse("businesses:pay_return"))
    return redirect(wompi.checkout_url(business, back, email=request.user.email))


@never_cache
@owner_even_if_suspended
def pay_return(request):
    """Wompi sends the owner back here with ?id=<transaction id>."""
    tx_id = request.GET.get("id", "").strip()
    tx = wompi.fetch_transaction(tx_id) if (tx_id and wompi.enabled()) else None
    status = (tx or {}).get("status")
    if status == "APPROVED":
        payment = wompi.handle_transaction(tx, expected_business=request.business)
        if payment:
            messages.success(request, "¡Pago recibido! Tu plan quedó al día.")
        else:
            messages.warning(
                request,
                "Recibimos tu pago, pero no pudimos aplicarlo solo. Escríbenos y lo revisamos.",
            )
    elif status == "PENDING" or (tx_id and tx is None):
        messages.info(
            request, "Tu pago está en proceso. Apenas Wompi lo confirme, tu plan queda al día."
        )
    elif status:
        messages.error(request, "El pago no se completó. Puedes intentarlo de nuevo.")
    return redirect("businesses:plan")


@csrf_exempt
@require_POST
def wompi_events(request):
    """Webhook for Wompi events (configure its URL in Wompi -> Desarrolladores -> Eventos)."""
    try:
        payload = json.loads(request.body or b"{}")
    except ValueError:
        return HttpResponseBadRequest("invalid json")
    if not wompi.verify_event(payload):
        logger.warning("Wompi: event with an invalid signature")
        return HttpResponse("invalid signature", status=401)
    if payload.get("event") == "transaction.updated":
        wompi.handle_transaction(((payload.get("data") or {}).get("transaction")) or {})
    return HttpResponse("ok")
