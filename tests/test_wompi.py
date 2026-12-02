import hashlib
import json
from datetime import timedelta
from unittest import mock
from urllib.parse import parse_qs, urlparse

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.businesses import wompi
from apps.businesses.models import Business, Payment

from .factories import UserFactory, add_staff, make_business

KEYS = {
    "WOMPI_PUBLIC_KEY": "pub_test_abc",
    "WOMPI_INTEGRITY_SECRET": "test_integrity_xyz",
    "WOMPI_EVENTS_SECRET": "test_events_123",
    "WOMPI_ENABLED": True,
}


@pytest.fixture
def wompi_on(settings):
    for k, v in KEYS.items():
        setattr(settings, k, v)
    return settings


@pytest.fixture
def paying(business):
    Business.objects.filter(pk=business.pk).update(monthly_price=50000)
    business.refresh_from_db()
    return business


def tx_for(business, **over):
    data = {
        "id": "12345-1700000000-11111",
        "status": "APPROVED",
        "currency": "COP",
        "amount_in_cents": 5000000,
        "reference": wompi.make_reference(business),
    }
    data.update(over)
    return data


def signed_event(tx, secret=KEYS["WOMPI_EVENTS_SECRET"], timestamp=1700000000):
    props = ["transaction.id", "transaction.status", "transaction.amount_in_cents"]
    raw = f"{tx['id']}{tx['status']}{tx['amount_in_cents']}{timestamp}{secret}"
    return {
        "event": "transaction.updated",
        "data": {"transaction": tx},
        "environment": "test",
        "signature": {"properties": props, "checksum": hashlib.sha256(raw.encode()).hexdigest()},
        "timestamp": timestamp,
    }


def post_event(client, payload):
    return client.post(
        reverse("wompi_events"), data=json.dumps(payload), content_type="application/json"
    )


# --- checkout -------------------------------------------------------------------------


def test_checkout_url_is_signed_for_current_price(wompi_on, paying):
    url = wompi.checkout_url(paying, "https://x.test/app/plan/pago/", email="a@b.co")
    q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
    assert url.startswith("https://checkout.wompi.co/p/")
    assert q["public-key"] == "pub_test_abc"
    assert q["amount-in-cents"] == "5000000"
    assert q["currency"] == "COP"
    assert wompi.business_id_from_reference(q["reference"]) == paying.pk
    expected = hashlib.sha256(f"{q['reference']}5000000COPtest_integrity_xyz".encode()).hexdigest()
    assert q["signature:integrity"] == expected
    assert q["customer-data:email"] == "a@b.co"


def test_checkout_uses_after_promo_price_once_due(wompi_on, paying):
    paying.price_after = 59900
    paying.price_change_on = timezone.localdate()
    assert wompi.effective_price(paying) == 59900


def test_pay_button_redirects_owner_to_wompi(client, wompi_on, owner, paying):
    client.force_login(owner)
    r = client.get(reverse("businesses:pay_wompi"))
    assert r.status_code == 302 and r.url.startswith("https://checkout.wompi.co/p/")
    plan = client.get(reverse("businesses:plan")).content.decode()
    assert "Pagar en línea" in plan


def test_pay_button_hidden_and_off_without_keys(client, settings, owner, paying):
    settings.WOMPI_ENABLED = False
    client.force_login(owner)
    assert "Pagar en línea" not in client.get(reverse("businesses:plan")).content.decode()
    r = client.get(reverse("businesses:pay_wompi"))
    assert r.status_code == 302 and r.url == reverse("businesses:plan")


def test_staff_cannot_pay(client, wompi_on, paying):
    staff = add_staff(paying)
    client.force_login(staff)
    assert client.get(reverse("businesses:pay_wompi")).status_code == 403


def test_suspended_owner_can_still_pay(client, wompi_on, owner, paying):
    Business.objects.filter(pk=paying.pk).update(is_active=False)
    client.force_login(owner)
    page = client.get(reverse("businesses:plan"))
    assert page.status_code == 403 and "Pagar en línea" in page.content.decode()
    r = client.get(reverse("businesses:pay_wompi"))
    assert r.status_code == 302 and r.url.startswith("https://checkout.wompi.co/p/")


# --- webhook --------------------------------------------------------------------------


def test_webhook_registers_one_month_and_reactivates(client, wompi_on, paying):
    Business.objects.filter(pk=paying.pk).update(is_active=False, paid_until=None)
    tx = tx_for(paying)
    r = post_event(client, signed_event(tx))
    assert r.status_code == 200
    paying.refresh_from_db()
    assert paying.is_active
    assert paying.paid_until > timezone.localdate() + timedelta(days=27)
    payment = Payment.objects.get(business=paying)
    assert payment.amount == 50000 and payment.external_id == tx["id"]


def test_webhook_retries_do_not_double_count(client, wompi_on, paying):
    tx = tx_for(paying)
    post_event(client, signed_event(tx))
    paying.refresh_from_db()
    first_until = paying.paid_until
    post_event(client, signed_event(tx))
    paying.refresh_from_db()
    assert Payment.objects.filter(business=paying).count() == 1
    assert paying.paid_until == first_until


def test_webhook_rejects_bad_signature(client, wompi_on, paying):
    r = post_event(client, signed_event(tx_for(paying), secret="wrong"))
    assert r.status_code == 401
    assert not Payment.objects.exists()


def test_webhook_rejects_tampered_amount(client, wompi_on, paying):
    payload = signed_event(tx_for(paying))
    payload["data"]["transaction"]["amount_in_cents"] = 100
    assert post_event(client, payload).status_code == 401


@pytest.mark.parametrize("status", ["DECLINED", "VOIDED", "ERROR", "PENDING"])
def test_webhook_ignores_unapproved(client, wompi_on, paying, status):
    r = post_event(client, signed_event(tx_for(paying, status=status)))
    assert r.status_code == 200
    assert not Payment.objects.exists()


def test_webhook_ignores_underpayment(client, wompi_on, paying):
    post_event(client, signed_event(tx_for(paying, amount_in_cents=1000000)))
    assert not Payment.objects.exists()


def test_webhook_ignores_foreign_reference(client, wompi_on, paying):
    post_event(client, signed_event(tx_for(paying, reference="otra-cosa-123")))
    assert not Payment.objects.exists()


def test_webhook_off_without_events_secret(client, wompi_on, paying):
    wompi_on.WOMPI_EVENTS_SECRET = ""
    assert post_event(client, signed_event(tx_for(paying))).status_code == 401


def test_webhook_needs_post(client, wompi_on):
    assert client.get(reverse("wompi_events")).status_code == 405


# --- return from checkout -------------------------------------------------------------


def test_return_applies_approved_transaction(client, wompi_on, owner, paying):
    client.force_login(owner)
    tx = tx_for(paying)
    with mock.patch.object(wompi, "fetch_transaction", return_value=tx) as fetch:
        r = client.get(reverse("businesses:pay_return") + f"?id={tx['id']}", follow=True)
    fetch.assert_called_once_with(tx["id"])
    assert "Pago recibido" in r.content.decode()
    assert Payment.objects.filter(business=paying, external_id=tx["id"]).exists()


def test_return_pending_shows_in_process(client, wompi_on, owner, paying):
    client.force_login(owner)
    tx = tx_for(paying, status="PENDING")
    with mock.patch.object(wompi, "fetch_transaction", return_value=tx):
        r = client.get(reverse("businesses:pay_return") + f"?id={tx['id']}", follow=True)
    assert "en proceso" in r.content.decode()
    assert not Payment.objects.exists()


def test_return_cannot_apply_another_business_payment(client, wompi_on, paying):
    other_owner = UserFactory()
    make_business(other_owner, name="Otro")
    client.force_login(other_owner)
    tx = tx_for(paying)  # transaction of a different business
    with mock.patch.object(wompi, "fetch_transaction", return_value=tx):
        client.get(reverse("businesses:pay_return") + f"?id={tx['id']}")
    assert not Payment.objects.exists()


def test_fetch_transaction_uses_sandbox_for_test_keys(wompi_on):
    import httpx

    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"data": {"id": "t1", "status": "APPROVED"}})

    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        data = wompi.fetch_transaction("t1", client=c)
    assert data["status"] == "APPROVED"
    assert seen["url"] == "https://sandbox.wompi.co/v1/transactions/t1"


def test_webhook_on_annual_plan_extends_a_year(client, wompi_on, paying):
    Business.objects.filter(pk=paying.pk).update(
        billing_months=12, monthly_price=50000, paid_until=None
    )
    paying.refresh_from_db()
    post_event(client, signed_event(tx_for(paying)))
    paying.refresh_from_db()
    assert paying.paid_until > timezone.localdate() + timedelta(days=360)
