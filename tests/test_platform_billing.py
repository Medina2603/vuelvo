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
    "owner_whatsapp": "300 123 4567",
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
    r = c.post(reverse("platform:new"), NEW)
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
    c.post(reverse("platform:new"), NEW)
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
    assert owner_client.get(reverse("platform:business", args=[business.id])).status_code == 403


def test_admin_login_goes_to_separate_panel(client, db):
    User.objects.create_user("yo@vuelvo.co", "clave-larga-123", is_staff=True)
    r = client.post(
        reverse("accounts:login"), {"username": "yo@vuelvo.co", "password": "clave-larga-123"}
    )
    assert r.url == reverse("platform:home")
    html = client.get(reverse("platform:home")).content.decode()
    assert "Admin técnico" in html and "Ingreso mensual" in html
    assert "Escanear" not in html  # business app navigation is not shown
    assert client.get(reverse("dashboard:home")).url == reverse("platform:home")


def test_admin_pages_render(client, business):
    c = staff_client(client)
    for name in [
        "platform:home",
        "platform:clients",
        "platform:new",
        "platform:leads",
        "platform:payments",
    ]:
        assert c.get(reverse(name)).status_code == 200, name
    html = c.get(reverse("platform:clients")).content.decode()
    assert business.name in html


def test_clients_filter_by_status(client, business, other_business):
    business.paid_until = timezone.localdate() - timedelta(days=2)
    business.save()
    c = staff_client(client)
    html = c.get(reverse("platform:clients") + "?estado=vencido").content.decode()
    assert business.name in html and other_business.name not in html


def test_owner_plan_page_and_banner(owner_client, business, settings):
    settings.PAYMENT_LINK_URL = "https://pagos.example/vuelvo"
    business.monthly_price = 49900
    business.paid_until = timezone.localdate() - timedelta(days=1)
    business.save()
    html = owner_client.get(reverse("businesses:plan")).content.decode()
    assert "https://pagos.example/vuelvo" in html
    assert "49.900" in html or "49,900" in html
    assert (
        "mensualidad está vencida" in owner_client.get(reverse("dashboard:home")).content.decode()
    )


def test_reminder_uses_owner_whatsapp(business):
    from apps.public.services import reminder_text

    business.phone = "604 444 5566"
    business.owner_whatsapp = "320 410 4359"
    business.monthly_price = 59900
    business.paid_until = timezone.localdate() - timedelta(days=1)
    assert business.owner_whatsapp_digits == "573204104359"
    assert "venció" in reminder_text(business) and "$59.900" in reminder_text(business)


def test_credentials_card_has_whatsapp_button(client, db):
    c = staff_client(client)
    html = c.post(reverse("platform:new"), NEW).content.decode()
    assert 'data-wa-phone="573001234567"' in html and "Enviar por WhatsApp" in html


def test_promo_price_switches_after_two_months(client, db):
    from freezegun import freeze_time

    c = staff_client(client)
    c.post(reverse("platform:new"), NEW | {"monthly_price": "40000", "first_payment": ""})
    b = Business.objects.get(name="Café Luna")
    assert b.monthly_price == 40000 and b.price_after == 59900
    change_on = b.price_change_on
    assert change_on == add_months(timezone.localdate(), 2)
    from apps.public.services import register_payment

    register_payment(b, amount=40000)
    b.refresh_from_db()
    assert b.monthly_price == 40000  # still in promo
    with freeze_time(f"{change_on.isoformat()} 15:00:00"):
        register_payment(b, amount=59900)
    b.refresh_from_db()
    assert b.monthly_price == 59900 and b.price_after is None


ANNUAL = NEW | {
    "owner_email": "anual@example.com",
    "business_name": "Barbería Anual",
    "billing_months": "12",
    "monthly_price": "599000",
}


def test_create_annual_client_first_payment_covers_a_year(client, db):
    c = staff_client(client)
    c.post(reverse("platform:new"), ANNUAL)
    b = Business.objects.get(name="Barbería Anual")
    assert b.is_annual and b.monthly_price == 599000
    assert b.paid_until == add_months(timezone.localdate(), 12)
    payment = Payment.objects.get(business=b)
    assert payment.amount == 599000 and payment.note == "Primer año"
    assert b.price_change_on is None  # promo never applies to annual plans


def test_annual_client_pages_say_anualidad(client, db):
    c = staff_client(client)
    c.post(reverse("platform:new"), ANNUAL)
    b = Business.objects.get(name="Barbería Anual")
    html = c.get(reverse("platform:business", args=[b.pk])).content.decode()
    assert "Anualidad" in html and "/año" in html


def test_switch_existing_client_to_annual(client, db):
    c = staff_client(client)
    c.post(reverse("platform:new"), NEW)
    b = Business.objects.get(name="Café Luna")
    c.post(
        reverse("platform:business", args=[b.pk]),
        {"action": "billing", "billing_months": "12", "monthly_price": "550000"},
    )
    b.refresh_from_db()
    assert b.is_annual and b.monthly_price == 550000
    before = b.paid_until
    c.post(
        reverse("platform:business", args=[b.pk]),
        {"action": "payment", "amount": "550000", "months": "12"},
    )
    b.refresh_from_db()
    assert b.paid_until == add_months(before, 12)


def test_mrr_counts_annual_plans_by_month(client, db):
    from apps.public.services import platform_stats

    c = staff_client(client)
    c.post(reverse("platform:new"), NEW)  # 50.000 / month
    c.post(reverse("platform:new"), ANNUAL)  # 599.000 / year
    assert platform_stats()["mrr"] == 50000 + 599000 // 12


# --- payment tracking ------------------------------------------------------------------


def test_new_client_records_start_date_and_first_payment_method(client, db):
    c = staff_client(client)
    c.post(reverse("platform:new"), NEW | {"first_payment_method": "nequi"})
    b = Business.objects.get(name="Café Luna")
    assert b.plan_started_on == timezone.localdate()
    p = Payment.objects.get(business=b)
    assert p.method == "nequi" and p.paid_on == timezone.localdate()


def test_register_backdated_payment_with_method(client, db):
    c = staff_client(client)
    c.post(reverse("platform:new"), NEW | {"first_payment": ""})
    b = Business.objects.get(name="Café Luna")
    yesterday = timezone.localdate() - timedelta(days=1)
    c.post(
        reverse("platform:business", args=[b.pk]),
        {
            "action": "payment",
            "amount": "50000",
            "months": "1",
            "paid_on": yesterday.isoformat(),
            "method": "bancolombia",
        },
    )
    p = Payment.objects.get(business=b)
    assert p.paid_on == yesterday and p.method == "bancolombia"
    html = c.get(reverse("platform:business", args=[b.pk])).content.decode()
    assert "Bancolombia" in html


def test_future_payment_date_is_rejected(client, db):
    c = staff_client(client)
    c.post(reverse("platform:new"), NEW | {"first_payment": ""})
    b = Business.objects.get(name="Café Luna")
    tomorrow = timezone.localdate() + timedelta(days=1)
    c.post(
        reverse("platform:business", args=[b.pk]),
        {"action": "payment", "amount": "50000", "months": "1", "paid_on": tomorrow.isoformat()},
    )
    assert not Payment.objects.filter(business=b).exists()


def test_edit_client_since_date(client, db):
    c = staff_client(client)
    c.post(reverse("platform:new"), NEW)
    b = Business.objects.get(name="Café Luna")
    c.post(
        reverse("platform:business", args=[b.pk]),
        {
            "action": "billing",
            "billing_months": "1",
            "monthly_price": "50000",
            "plan_started_on": "2026-10-03",
        },
    )
    b.refresh_from_db()
    assert b.plan_started_on == date(2026, 10, 3)


def test_payments_filter_by_month_and_method(client, db):
    c = staff_client(client)
    c.post(reverse("platform:new"), NEW | {"first_payment_method": "nequi"})
    c.post(
        reverse("platform:new"),
        NEW | {"owner_email": "otro@example.com", "business_name": "Pan Sol"},
    )
    month = timezone.localdate().strftime("%Y-%m")
    html = c.get(reverse("platform:payments"), {"mes": month, "medio": "nequi"}).content.decode()
    assert "Café Luna" in html and "Pan Sol" not in html
    assert "1 pago · total válido" in html


def test_clients_and_payments_csv_export(client, db):
    c = staff_client(client)
    c.post(reverse("platform:new"), NEW | {"business_name": "=HYPERLINK(1)"})
    r = c.get(reverse("platform:clients"), {"formato": "csv"})
    assert r["Content-Type"].startswith("text/csv")
    body = r.content.decode("utf-8-sig")
    assert body.splitlines()[0].startswith("Negocio;Dueño;Correo")
    assert "'=HYPERLINK(1)" in body  # spreadsheet formulas neutralised
    r = c.get(reverse("platform:payments"), {"formato": "csv"})
    assert "50000" in r.content.decode("utf-8-sig")


def test_csv_export_is_staff_only(client, db):
    r = client.get(reverse("platform:payments"), {"formato": "csv"})
    assert r.status_code in (302, 403)


def test_home_agenda_lists_upcoming_charges(client, db):
    c = staff_client(client)
    c.post(reverse("platform:new"), NEW)  # paid one month: due in ~30 days
    c.post(
        reverse("platform:new"),
        NEW | {"owner_email": "otro@example.com", "business_name": "Pan Sol", "first_payment": ""},
    )
    b = Business.objects.get(name="Pan Sol")
    Business.objects.filter(pk=b.pk).update(paid_until=timezone.localdate() + timedelta(days=3))
    html = c.get(reverse("platform:home")).content.decode()
    assert "Agenda de cobros" in html and "Pan Sol" in html and "en 3 días" in html


# --- edit / void payments ------------------------------------------------------------


def _client_with_payments(c, n=1):
    c.post(reverse("platform:new"), NEW | {"first_payment_method": "nequi"})
    b = Business.objects.get(name="Café Luna")
    for _ in range(n - 1):
        c.post(
            reverse("platform:business", args=[b.pk]),
            {"action": "payment", "amount": "50000", "months": "1"},
        )
    b.refresh_from_db()
    return b


def test_edit_payment_fixes_amount_method_and_latest_end(client, db):
    c = staff_client(client)
    b = _client_with_payments(c)
    p = Payment.objects.get(business=b)
    new_end = b.paid_until + timedelta(days=10)
    r = c.post(
        reverse("platform:payment_edit", args=[p.pk]),
        {
            "action": "edit",
            "amount": "45000",
            "paid_on": p.paid_on.isoformat(),
            "method": "daviplata",
            "period_end": new_end.isoformat(),
            "note": "corregido",
        },
    )
    assert r.status_code == 302
    p.refresh_from_db()
    b.refresh_from_db()
    assert (p.amount, p.method, p.note) == (45000, "daviplata", "corregido")
    assert b.paid_until == new_end


def test_void_latest_payment_rolls_paid_until_back(client, db):
    from apps.public.services import platform_stats

    c = staff_client(client)
    b = _client_with_payments(c, n=2)
    first_end = add_months(timezone.localdate(), 1)
    latest = Payment.objects.filter(business=b).order_by("-period_end").first()
    c.post(
        reverse("platform:payment_edit", args=[latest.pk]),
        {"action": "void", "reason": "registrado dos veces"},
    )
    latest.refresh_from_db()
    b.refresh_from_db()
    assert latest.is_voided and latest.void_reason == "registrado dos veces"
    assert b.paid_until == first_end
    assert platform_stats()["collected_month"] == 50000  # voided money does not count
    html = c.get(reverse("platform:business", args=[b.pk])).content.decode()
    assert "Anulado" in html


def test_void_only_payment_leaves_client_without_payments(client, db):
    c = staff_client(client)
    b = _client_with_payments(c)
    p = Payment.objects.get(business=b)
    c.post(reverse("platform:payment_edit", args=[p.pk]), {"action": "void", "reason": "error"})
    b.refresh_from_db()
    assert b.paid_until is None and b.billing_status == "sin_pago"


def test_void_needs_reason_and_voided_payment_is_frozen(client, db):
    c = staff_client(client)
    b = _client_with_payments(c)
    p = Payment.objects.get(business=b)
    c.post(reverse("platform:payment_edit", args=[p.pk]), {"action": "void", "reason": ""})
    p.refresh_from_db()
    assert not p.is_voided
    c.post(reverse("platform:payment_edit", args=[p.pk]), {"action": "void", "reason": "error"})
    c.post(
        reverse("platform:payment_edit", args=[p.pk]),
        {
            "action": "edit",
            "amount": "1",
            "paid_on": p.paid_on.isoformat(),
            "period_end": p.period_end.isoformat(),
        },
    )
    p.refresh_from_db()
    assert p.amount == 50000


def test_wompi_payment_amount_cannot_be_edited(client, db):
    c = staff_client(client)
    b = _client_with_payments(c)
    p = Payment.objects.get(business=b)
    Payment.objects.filter(pk=p.pk).update(method="wompi", external_id="tx-1")
    c.post(
        reverse("platform:payment_edit", args=[p.pk]),
        {
            "action": "edit",
            "amount": "1",
            "paid_on": p.paid_on.isoformat(),
            "period_end": p.period_end.isoformat(),
        },
    )
    p.refresh_from_db()
    assert p.amount == 50000


def test_payment_edit_is_staff_only(client, db):
    staff = staff_client(client)
    b = _client_with_payments(staff)
    p = Payment.objects.get(business=b)
    staff.logout()
    owner = b.owner
    client.force_login(owner)
    r = client.post(
        reverse("platform:payment_edit", args=[p.pk]), {"action": "void", "reason": "x"}
    )
    assert r.status_code == 403
    p.refresh_from_db()
    assert not p.is_voided


def test_date_inputs_are_prefilled_in_iso_format(client, db):
    c = staff_client(client)
    b = _client_with_payments(c)
    p = Payment.objects.get(business=b)
    html = c.get(reverse("platform:payment_edit", args=[p.pk])).content.decode()
    assert f'value="{p.paid_on.isoformat()}"' in html
    assert f'value="{p.period_end.isoformat()}"' in html
    html = c.get(reverse("platform:business", args=[b.pk])).content.decode()
    assert f'value="{b.paid_until.isoformat()}"' in html
