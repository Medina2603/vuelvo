"""Wompi (Bancolombia) payments for the monthly subscription.

Flow:
1. The owner clicks "Pagar" -> `checkout_url()` builds a signed Web Checkout link
   (Nequi, PSE, cards, Bancolombia) for the business's current monthly price.
2. Wompi sends `transaction.updated` events to our webhook. `verify_event()` checks the
   checksum with WOMPI_EVENTS_SECRET and `handle_transaction()` registers the payment.
3. When the owner comes back (redirect URL carries `?id=<transaction id>`), we also ask
   Wompi for that transaction, so the plan is updated even if the webhook is late.

Every path goes through `handle_transaction()`, which is idempotent (one Payment per
Wompi transaction id) and only accepts APPROVED transactions for the right amount.
Without keys the feature is off and "Mi plan" keeps the manual options.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import time
import uuid
from urllib.parse import urlencode

import httpx
from django.conf import settings
from django.db import IntegrityError, transaction

logger = logging.getLogger(__name__)

CHECKOUT_URL = "https://checkout.wompi.co/p/"
REFERENCE_PREFIX = "vuelvo"


def enabled() -> bool:
    return settings.WOMPI_ENABLED


def is_sandbox() -> bool:
    return settings.WOMPI_PUBLIC_KEY.startswith("pub_test_")


def api_base() -> str:
    return "https://sandbox.wompi.co/v1" if is_sandbox() else "https://production.wompi.co/v1"


def effective_price(business) -> int:
    """Price the owner pays today (applies a scheduled promo end without saving)."""
    from django.utils import timezone

    today = timezone.localdate()
    if business.price_after and business.price_change_on and today >= business.price_change_on:
        return business.price_after
    return business.monthly_price


def make_reference(business) -> str:
    return f"{REFERENCE_PREFIX}-{business.pk.hex}-{int(time.time())}"


def business_id_from_reference(reference: str) -> uuid.UUID | None:
    parts = (reference or "").split("-")
    if len(parts) != 3 or parts[0] != REFERENCE_PREFIX:
        return None
    try:
        return uuid.UUID(hex=parts[1])
    except ValueError:
        return None


def integrity_signature(reference: str, amount_in_cents: int, currency: str = "COP") -> str:
    raw = f"{reference}{amount_in_cents}{currency}{settings.WOMPI_INTEGRITY_SECRET}"
    return hashlib.sha256(raw.encode()).hexdigest()


def checkout_url(business, redirect_url: str, email: str = "") -> str:
    amount_in_cents = effective_price(business) * 100
    reference = make_reference(business)
    params = {
        "public-key": settings.WOMPI_PUBLIC_KEY,
        "currency": "COP",
        "amount-in-cents": amount_in_cents,
        "reference": reference,
        "signature:integrity": integrity_signature(reference, amount_in_cents),
        "redirect-url": redirect_url,
    }
    if email:
        params["customer-data:email"] = email
    return f"{CHECKOUT_URL}?{urlencode(params)}"


def _dig(data: dict, path: str):
    value = data
    for key in path.split("."):
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


def verify_event(payload: dict) -> bool:
    """Check Wompi's event checksum: sha256(values of signature.properties + timestamp + secret)."""
    secret = settings.WOMPI_EVENTS_SECRET
    signature = payload.get("signature") or {}
    properties = signature.get("properties") or []
    checksum = str(signature.get("checksum") or "")
    if not secret or not properties or not checksum:
        return False
    data = payload.get("data") or {}
    values = "".join(str(_dig(data, prop)) for prop in properties)
    expected = hashlib.sha256(f"{values}{payload.get('timestamp')}{secret}".encode()).hexdigest()
    return hmac.compare_digest(expected, checksum.lower())


def fetch_transaction(transaction_id: str, client: httpx.Client | None = None) -> dict | None:
    """Ask Wompi for a transaction (public endpoint). Returns its data or None."""
    try:
        if client is None:
            with httpx.Client(timeout=10) as c:
                response = c.get(f"{api_base()}/transactions/{transaction_id}")
        else:
            response = client.get(f"{api_base()}/transactions/{transaction_id}")
    except httpx.HTTPError:
        logger.warning("Wompi: could not fetch transaction %s", transaction_id, exc_info=True)
        return None
    if response.status_code != 200:
        logger.warning("Wompi: transaction %s -> HTTP %s", transaction_id, response.status_code)
        return None
    return (response.json() or {}).get("data")


def handle_transaction(tx: dict, expected_business=None):
    """Register an APPROVED Wompi transaction as one billing period paid; returns the Payment.

    Safe to call many times for the same transaction (webhook retries, redirect + webhook).
    """
    from apps.businesses.models import Business, Payment
    from apps.public.services import register_payment

    tx = tx or {}
    tx_id = str(tx.get("id") or "")
    if not tx_id or tx.get("status") != "APPROVED" or tx.get("currency", "COP") != "COP":
        return None
    business_id = business_id_from_reference(tx.get("reference", ""))
    if business_id is None:
        logger.warning("Wompi: unknown reference %r (tx %s)", tx.get("reference"), tx_id)
        return None
    if expected_business is not None and expected_business.pk != business_id:
        logger.warning("Wompi: tx %s belongs to another business", tx_id)
        return None
    existing = Payment.objects.filter(external_id=tx_id).first()
    if existing:
        return existing
    business = Business.objects.filter(pk=business_id).first()
    if business is None:
        return None
    amount = int(tx.get("amount_in_cents") or 0) // 100
    if amount < effective_price(business):
        logger.warning("Wompi: tx %s paid %s, below the price of %s", tx_id, amount, business)
        return None
    try:
        with transaction.atomic():
            payment = register_payment(
                business, amount=amount, note=f"Wompi {tx_id}", method="wompi"
            )
            payment.external_id = tx_id
            payment.save(update_fields=["external_id", "updated_at"])
    except IntegrityError:  # the same transaction was registered concurrently
        return Payment.objects.filter(external_id=tx_id).first()
    return payment
