from datetime import date, timedelta

from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.businesses.models import Business, Payment
from apps.public.services import add_months


def staff_client(client):
    staff = User.objects.create_user("yo@vuelvo.co", "clave-larga-123", is_staff=True)
    client.force_login(staff)
    return client


NEW = {
    "owner_name": "Marta",
    "owner_email": "marta@example.com",
    "password": "inicial123",
    "business_name": "Café Luna",
    "category": "cafe",
    "city": "Medellín",
    "monthly_price": "50000",
    "first_payment": "on",
}


def test_add_months():
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)
    assert add_months(date(2026, 11, 15), 2) == date(2027, 1, 15)


def test_create_client_with_password_and_first_payment(client, db):
    c = staff_client(client)
    r = c.post(reverse("platform:home"), NEW)
    assert r.status_code == 200
    html = r.content.decode()
    assert "inicial123" in html and "marta@example.com" in html
    b = Business.objects.get(name="Café Luna")
    assert b.monthly_price == 50000
    assert b.paid_until == add_months(timezone.localdate(), 1)
    assert Payment.objects.get(business=b).amount == 50000
    owner = b.owner
    assert owner.check_password("inicial123") and owner.must_change_password
    # Owner logs in with those credentials
    c.logout()
    r = c.post(
        reverse("accounts:login"), {"username": "marta@example.com", "password": "inicial123"}
    )
    assert r.status_code == 302
    assert "Cambia tu contraseña" in c.get(reverse("dashboard:home")).content.decode()


def test_owner_changes_password_clears_flag(client, db):
    c = staff_client(client)
    c.post(reverse("platform:home"), NEW)
    c.logout()
    owner = User.objects.get(email="marta@example.com")
    c.force_login(owner)
    r = c.post(
        reverse("accounts:password_change"),
        {
            "old_password": "inicial123",
            "new_password1": "mi-clave-nueva-77",
            "new_password2": "mi-clave-nueva-77",
        },
    )
    assert r.status_code == 302
    owner.refresh_from_db()
    assert not owner.must_change_password and owner.check_password("mi-clave-nueva-77")


def test_platform_resets_owner_password(client, business):
    c = staff_client(client)
    r = c.post(
        reverse("platform:business", args=[business.id]),
        {"action": "password", "password": "otra-clave-9"},
    )
    assert "otra-clave-9" in r.content.decode()
    business.owner.refresh_from_db()
    assert business.owner.check_password("otra-clave-9") and business.owner.must_change_password


def test_register_payment_extends_and_reactivates(client, business):
    business.is_active = False
    business.paid_until = timezone.localdate() + timedelta(days=10)
    business.save()
    c = staff_client(client)
    c.post(
        reverse("platform:business", args=[business.id]),
        {"action": "payment", "amount": "50000", "months": "2", "note": "Nequi"},
    )
    business.refresh_from_db()
    assert business.is_active
    assert business.paid_until == add_months(timezone.localdate() + timedelta(days=10), 2)


def test_billing_status(business):
    today = timezone.localdate()
    assert business.billing_status == "sin_pago"
    business.paid_until = today - timedelta(days=1)
    assert business.billing_status == "vencido"
    business.paid_until = today + timedelta(days=3)
    assert business.billing_status == "por_vencer"
    business.paid_until = today + timedelta(days=20)
    assert business.billing_status == "al_dia"


def test_platform_pages_need_staff(owner_client, business):
    assert owner_client.get(reverse("platform:business", args=[business.id])).status_code == 302
