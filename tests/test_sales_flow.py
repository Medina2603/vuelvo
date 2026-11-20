from django.core import mail
from django.urls import reverse

from apps.accounts.models import User
from apps.businesses.models import Business
from apps.public.models import Lead

LEAD = {
    "name": "Marta",
    "business_name": "Café Luna",
    "category": "cafe",
    "city": "Medellín",
    "phone": "300 123 4567",
    "email": "marta@example.com",
    "preference": "visita",
}


def test_landing_has_demo_form_and_screens(client, db):
    html = client.get("/").content.decode()
    assert 'id="demo"' in html and "Agenda una demo" in html
    assert "img/screens/dashboard" in html and "Google Wallet" in html


def test_demo_request_saves_lead_and_notifies(client, db):
    r = client.post(reverse("public:demo"), LEAD)
    assert r.status_code == 200 and "Gracias, Marta" in r.content.decode()
    lead = Lead.objects.get()
    assert lead.whatsapp_digits == "573001234567"
    assert mail.outbox[0].to == ["ventas@selloclub.test"]


def test_demo_request_invalid_shows_errors(client, db):
    r = client.post(reverse("public:demo"), LEAD | {"phone": "12"})
    assert r.status_code == 200 and not Lead.objects.exists()
    assert "Revisa los campos" in r.content.decode()


def test_demo_honeypot(client, db):
    client.post(reverse("public:demo"), LEAD | {"website": "x"})
    assert not Lead.objects.exists()


def test_public_signup_closed_redirects_to_demo(client, db, settings):
    settings.PUBLIC_SIGNUP = False
    r = client.get(reverse("accounts:register"))
    assert r.status_code == 302 and r.url == "/#demo"
    r = client.post(
        reverse("accounts:register"),
        {"first_name": "X", "email": "x@example.com", "password": "una-clave-larga-99"},
    )
    assert not User.objects.filter(email="x@example.com").exists()


def test_onboarding_closed_for_non_staff(client, db, settings):
    from .factories import UserFactory

    settings.PUBLIC_SIGNUP = False
    client.force_login(UserFactory())
    assert client.get(reverse("businesses:onboarding")).status_code == 403


def test_platform_requires_staff(owner_client):
    r = owner_client.get(reverse("platform:home"))
    assert r.status_code == 403


def test_platform_creates_client_with_password_link(client, db):
    staff = User.objects.create_user("yo@selloclub.co", "clave-larga-123", is_staff=True)
    client.force_login(staff)
    lead = Lead.objects.create(**LEAD)
    r = client.post(
        reverse("platform:new"),
        {
            "owner_name": "Marta",
            "owner_email": "marta@example.com",
            "business_name": "Café Luna",
            "category": "cafe",
            "city": "Medellín",
            "lead": str(lead.pk),
            "password": "inicial123",
            "owner_whatsapp": "3001234567",
        },
    )
    assert r.status_code == 200
    business = Business.objects.get(name="Café Luna")
    owner = business.owner
    assert owner.email == "marta@example.com" and owner.check_password("inicial123")
    assert business.memberships.get(user=owner).role == "owner"
    lead.refresh_from_db()
    assert lead.status == "cliente"
    assert "inicial123" in r.content.decode()
    # A "choose your password" email is also sent (works once SMTP is configured)
    assert "/cuenta/recuperar/" in mail.outbox[-1].body


def test_platform_toggle_business(client, business):
    staff = User.objects.create_user("yo@selloclub.co", "clave-larga-123", is_staff=True)
    client.force_login(staff)
    client.post(reverse("platform:toggle", args=[business.id]))
    business.refresh_from_db()
    assert not business.is_active


def test_logo_is_optimized(owner_client, business):
    import io

    from django.core.files.uploadedfile import SimpleUploadedFile
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (2400, 1200), "red").save(buf, "PNG")
    data = {
        "name": business.name,
        "category": business.category,
        "timezone": business.timezone,
        "logo": SimpleUploadedFile("big.png", buf.getvalue(), content_type="image/png"),
    }
    owner_client.post(reverse("businesses:settings"), data)
    business.refresh_from_db()
    business.logo.open("rb")
    assert max(Image.open(business.logo).size) == 800


def test_ensure_admin(db, settings, capsys):
    from django.core.management import call_command

    settings.ADMIN_EMAIL = "Jefe@Example.com"
    call_command("ensure_admin")
    user = User.objects.get(email="jefe@example.com")
    assert user.is_staff and user.is_superuser and not user.has_usable_password()
    assert "/cuenta/recuperar/" in capsys.readouterr().out
    user.set_password("una-clave-larga-99")
    user.save()
    call_command("ensure_admin")
    assert "ADMIN PASSWORD LINK" not in capsys.readouterr().out


def test_landing_plans(client, db):
    html = client.get("/").content.decode()
    assert 'id="planes"' in html and "59.900" in html and "599.000" in html
    assert "Fundadores" not in html and "89.900" not in html


def test_demo_request_saves_plan(client, db):
    client.post(reverse("public:demo"), LEAD | {"plan": "promo_noviembre"})
    assert Lead.objects.get().plan == "promo_noviembre"


def test_promo_banner_only_until_end_date(client, db, settings):
    from datetime import date

    settings.PROMO_END = date(2099, 1, 1)
    html = client.get("/").content.decode()
    assert "2 primeros meses a $40.000" in html
    settings.PROMO_END = date(2000, 1, 1)
    assert "2 primeros meses a $40.000" not in client.get("/").content.decode()


def test_non_admin_never_loops_on_admin_panel(owner_client):
    r = owner_client.get(reverse("accounts:login") + "?next=/plataforma/clientes/", follow=True)
    assert r.status_code == 403 and len(r.redirect_chain) == 1


def test_customer_pages_show_discreet_promo_and_track_referral(client, business):
    html = client.get(reverse("members:join", args=[business.slug])).content.decode()
    assert "¿Tienes un negocio?" in html and f"/?ref={business.slug}#planes" in html
    landing = client.get(f"/?ref={business.slug}").content.decode()
    assert f'name="referred_from" value="{business.name}"' in landing
    client.post(reverse("public:demo"), LEAD | {"referred_from": business.name})
    assert Lead.objects.get().referred_from == business.name
