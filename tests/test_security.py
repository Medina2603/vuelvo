"""Security regression tests (open redirects, brute force, XSS escaping, access control)."""

from django.urls import reverse

from apps.accounts.models import User
from apps.public.models import Lead

from .factories import MemberFactory


def _staff(client):
    u = User.objects.create_user("yo@vuelvo.co", "clave-larga-123", is_staff=True)
    client.force_login(u)
    return client


def test_admin_toggle_ignores_external_next(client, business):
    c = _staff(client)
    r = c.post(reverse("platform:toggle", args=[business.id]), {"next": "https://malo.example/"})
    assert r.status_code == 302 and "malo.example" not in r.url


def test_django_admin_login_is_rate_limited(client, db):
    url = reverse("admin:login")
    for _ in range(20):
        client.post(url, {"username": "x@y.co", "password": "nope"})
    assert client.post(url, {"username": "x@y.co", "password": "nope"}).status_code == 429


def test_login_is_rate_limited(client, db):
    url = reverse("accounts:login")
    for _ in range(30):
        client.post(url, {"username": "x@y.co", "password": "nope"})
    assert client.post(url, {"username": "x@y.co", "password": "nope"}).status_code == 429


def test_enter_by_phone_is_rate_limited(client, business):
    url = reverse("members:enter", args=[business.slug])
    for i in range(10):
        client.post(url, {"celular": f"31100000{i:02d}"})
    assert client.post(url, {"celular": "3110000099"}).status_code == 429


def test_member_name_is_escaped_everywhere(owner_client, business):
    m = MemberFactory(business=business, name='<script>alert("x")</script>')
    for url in [reverse("members_app:list"), reverse("members_app:detail", args=[m.pk])]:
        html = owner_client.get(url).content.decode()
        assert '<script>alert("x")</script>' not in html and "&lt;script&gt;" in html
    card = owner_client.get(m.card_url(absolute=False)).content.decode()
    assert '<script>alert("x")</script>' not in card


def test_lead_message_is_escaped_in_admin_panel(client, db):
    Lead.objects.create(
        name="<b>x</b>",
        business_name="<img src=x onerror=alert(1)>",
        category="cafe",
        city="M",
        phone="3001234567",
        message="<script>1</script>",
    )
    html = _staff(client).get(reverse("platform:leads")).content.decode()
    assert "<img src=x onerror" not in html and "<script>1</script>" not in html


def test_card_needs_signed_token(client, member):
    url = reverse("members:card", args=[member.serial_number])
    assert client.get(url + "?t=" + "a" * 43).status_code == 404


def test_cron_and_platform_not_public(client, db):
    assert client.get(reverse("cron")).status_code == 404
    assert client.get(reverse("platform:home")).status_code == 302


def test_staff_cannot_adjust_or_export(staff_client, member):
    assert staff_client.get(reverse("members_app:export")).status_code == 403
    r = staff_client.post(
        reverse("members_app:adjust", args=[member.pk]), {"delta": 5, "note": "x"}
    )
    assert r.status_code == 403


def test_logo_upload_rejects_non_images(owner_client, business):
    from django.core.files.uploadedfile import SimpleUploadedFile

    bad = SimpleUploadedFile("logo.png", b"<?php echo 1; ?>", content_type="image/png")
    owner_client.post(
        reverse("businesses:settings"),
        {
            "name": business.name,
            "category": business.category,
            "timezone": business.timezone,
            "logo": bad,
        },
    )
    business.refresh_from_db()
    assert not business.logo


def test_password_reset_is_rate_limited(client, db, owner):
    from django.core import mail
    from django.urls import reverse

    url = reverse("accounts:password_reset")
    codes = [client.post(url, {"email": owner.email}).status_code for _ in range(5)]
    assert codes[:3] == [302, 302, 302]
    assert codes[3] in (403, 429)  # 4th request for the same address is blocked
    assert len(mail.outbox) == 3


def test_password_reset_does_not_reveal_accounts(client, db):
    from django.core import mail
    from django.urls import reverse

    r = client.post(reverse("accounts:password_reset"), {"email": "nadie@ejemplo.com"})
    assert r.status_code == 302 and r.url == reverse("accounts:password_reset_done")
    assert len(mail.outbox) == 0


def test_login_is_rate_limited_per_account(client, db, owner):
    from django.urls import reverse

    url = reverse("accounts:login")
    codes = []
    for i in range(11):
        codes.append(
            client.post(
                url,
                {"username": owner.email, "password": "mala"},
                REMOTE_ADDR=f"10.0.0.{i}",
            ).status_code
        )
    assert codes[-1] in (403, 429)


def test_reset_links_expire_in_two_hours(settings):
    assert settings.PASSWORD_RESET_TIMEOUT == 7200


def test_welcome_link_lasts_three_days_but_reset_link_two_hours(client, db, owner):
    from datetime import timedelta
    from unittest import mock

    from django.contrib.auth.tokens import default_token_generator
    from django.utils import timezone

    from apps.accounts.tokens import any_password_token_generator, welcome_token_generator

    welcome = welcome_token_generator.make_token(owner)
    reset = default_token_generator.make_token(owner)
    later = timezone.now().replace(tzinfo=None) + timedelta(days=1)
    with (
        mock.patch.object(welcome_token_generator, "_now", return_value=later),
        mock.patch.object(default_token_generator, "_now", return_value=later),
    ):
        assert any_password_token_generator.check_token(owner, welcome)
        assert not any_password_token_generator.check_token(owner, reset)
    much_later = later + timedelta(days=3)
    with mock.patch.object(welcome_token_generator, "_now", return_value=much_later):
        assert not welcome_token_generator.check_token(owner, welcome)
