from django.core import mail
from django.urls import reverse

from apps.members.models import Member
from apps.members.tokens import card_token
from apps.stamps.models import CardEvent


def join_data(**overrides):
    data = {
        "name": "Laura Gómez",
        "email": "laura@example.com",
        "phone": "3001234567",
        "consent": "on",
    }
    data.update(overrides)
    return data


def test_join_page_shows_goal(client, business):
    html = client.get(reverse("members:join", args=[business.slug])).content.decode()
    assert 'Junta <strong class="font-semibold">8</strong> sellos' in html
    assert "Ley 1581" in html


def test_join_creates_member_with_consent(client, business):
    response = client.post(reverse("members:join", args=[business.slug]), join_data())
    assert response.status_code == 302
    member = Member.objects.get()
    assert member.consent_at is not None
    assert member.source == "poster"
    assert len(member.short_code) == 10
    assert not set(member.short_code) & set("01OI")
    assert len(member.apple_auth_token) >= 32
    assert "listo" in response.url and f"t={card_token(member)}" in response.url
    assert len(mail.outbox) == 1 and member.card_url() in mail.outbox[0].body


def test_join_requires_consent(client, business):
    response = client.post(reverse("members:join", args=[business.slug]), join_data(consent=""))
    assert response.status_code == 200
    assert not Member.objects.exists()


def test_join_welcome_stamps_credited_on_first_visit(client, business):
    from apps.stamps.services import add_stamps

    business.program.welcome_stamps = 2
    business.program.save()
    client.post(reverse("members:join", args=[business.slug]), join_data())
    member = Member.objects.get()
    assert member.current_stamps == 0 and member.welcome_pending == 2
    assert not CardEvent.objects.filter(member=member).exists()
    add_stamps(member)
    member.refresh_from_db()
    assert member.current_stamps == 3 and member.welcome_pending == 0
    assert set(CardEvent.objects.filter(member=member).values_list("kind", flat=True)) == {
        "welcome",
        "stamp",
    }


def test_duplicate_email_opens_existing_card(client, business):
    url = reverse("members:join", args=[business.slug])
    client.post(url, join_data())
    member = Member.objects.get()
    response = client.post(
        url, join_data(email="LAURA@example.com", name="Otra", phone="3110000000")
    )
    assert response.status_code == 302 and response.url == member.card_url(absolute=False)
    assert Member.objects.count() == 1


def test_same_email_in_other_business_is_a_new_member(client, business, other_business):
    client.post(reverse("members:join", args=[business.slug]), join_data())
    client.post(reverse("members:join", args=[other_business.slug]), join_data())
    assert Member.objects.count() == 2


def test_honeypot_stores_nothing(client, business):
    response = client.post(
        reverse("members:join", args=[business.slug]), join_data(website="http://spam")
    )
    assert response.status_code == 200
    assert not Member.objects.exists()


def test_join_rate_limit(client, business, settings):
    url = reverse("members:join", args=[business.slug])
    for i in range(10):
        client.post(url, join_data(email=f"p{i}@example.com", phone=f"30012345{i:02d}"))
    response = client.post(url, join_data(email="extra@example.com", phone="3009999999"))
    assert response.status_code == 429
    assert Member.objects.count() == 10


def test_card_requires_valid_token(client, member):
    url = reverse("members:card", args=[member.serial_number])
    assert client.get(url).status_code == 404
    assert client.get(url + "?t=falso").status_code == 404
    response = client.get(member.card_url(absolute=False))
    assert response.status_code == 200
    html = response.content.decode()
    assert member.short_code in html
    assert "<svg" in html  # QR


def test_card_htmx_partial_and_manifest(client, member):
    url = member.card_url(absolute=False)
    partial = client.get(url, HTTP_HX_REQUEST="true")
    assert 'id="card-live"' in partial.content.decode()
    assert "<html" not in partial.content.decode()
    manifest = client.get(
        reverse("members:card_manifest", args=[member.serial_number]) + f"?t={card_token(member)}"
    ).json()
    assert manifest["start_url"] == url
    assert manifest["display"] == "standalone"


def test_done_page_hides_disabled_wallets(client, business):
    response = client.post(reverse("members:join", args=[business.slug]), join_data())
    html = client.get(response.url).content.decode()
    assert "Ver mi tarjeta en línea" in html
    assert "Agregar a Apple Wallet" not in html
    assert "Agregar a Google Wallet" not in html


def test_privacy_page(client, business):
    assert client.get(reverse("members:privacy", args=[business.slug])).status_code == 200


def test_inactive_business_join_404(client, business):
    business.is_active = False
    business.save()
    assert client.get(reverse("members:join", args=[business.slug])).status_code == 404


def test_join_requires_phone(client, business):
    r = client.post(reverse("members:join", args=[business.slug]), join_data(phone=""))
    assert r.status_code == 200 and not Member.objects.exists()


def test_same_phone_different_email_is_same_person(client, business):
    url = reverse("members:join", args=[business.slug])
    client.post(url, join_data())
    r = client.post(url, join_data(email="otro@example.com", phone="300 123 4567"))
    assert r.status_code == 302 and "/c/" in r.url
    assert Member.objects.count() == 1


def test_device_remembers_card_on_rescan(client, business):
    url = reverse("members:join", args=[business.slug])
    client.post(url, join_data())
    member = Member.objects.get()
    r = client.get(url)
    assert r.status_code == 302 and r.url == member.card_url(absolute=False)
    assert "Tu correo" in client.get(url + "?otra=1").content.decode()


def test_recover_sends_link_without_revealing(client, business):
    url = reverse("members:join", args=[business.slug])
    client.post(url, join_data())
    mail.outbox.clear()
    rec = reverse("members:recover", args=[business.slug])
    r = client.post(rec, {"contacto": "3001234567"})
    assert "Revisa tu correo" in r.content.decode() and len(mail.outbox) == 1
    r = client.post(rec, {"contacto": "nadie@example.com"})
    assert "Revisa tu correo" in r.content.decode() and len(mail.outbox) == 1


def test_enter_with_phone_opens_card(client, business):
    from django.test import Client

    client.post(reverse("members:join", args=[business.slug]), join_data())
    member = Member.objects.get()
    other = Client()  # another phone, no cookie
    r = other.post(reverse("members:enter", args=[business.slug]), {"celular": "300 123 4567"})
    assert r.status_code == 302 and r.url == member.card_url(absolute=False)
    r = other.post(
        reverse("members:enter", args=[business.slug]), {"celular": "3119999999"}, follow=True
    )
    html = r.content.decode()
    assert "No encontramos ese celular" in html and 'value="3119999999"' in html
    # the signup form still posts to the join URL and works
    assert f'action="{reverse("members:join", args=[business.slug])}"' in html
    r = other.post(
        reverse("members:join", args=[business.slug]),
        join_data(email="nuevo@example.com", phone="3119999999"),
    )
    assert r.status_code == 302 and Member.objects.count() == 2


def test_enter_validates_phone_format(client, business):
    url = reverse("members:enter", args=[business.slug])
    for value, msg in [
        ("", "Escribe tu número"),
        ("12", "no parece válido"),
        ("abc", "Escribe tu número"),
    ]:
        html = client.post(url, {"celular": value}, follow=True).content.decode()
        assert msg in html


def test_wallets_hidden_when_not_approved(client, business, settings):
    settings.WALLETS_VISIBLE = False
    settings.GOOGLE_WALLET_ENABLED = True
    settings.WALLETWALLET_ENABLED = True
    r = client.post(reverse("members:join", args=[business.slug]), join_data(), follow=True)
    html = r.content.decode()
    assert "Wallet" not in html
    landing = client.get("/").content.decode()
    assert 'id="wallets"' not in landing and "Wallet" not in landing


def test_google_only_visible_while_apple_pending(client, business, settings):
    settings.WALLETS_VISIBLE = False
    settings.GOOGLE_WALLET_VISIBLE = True
    settings.GOOGLE_WALLET_ENABLED = True
    settings.WALLETWALLET_ENABLED = True
    r = client.post(reverse("members:join", args=[business.slug]), join_data(), follow=True)
    html = r.content.decode()
    assert "/wallet/google/" in html or 'data-wallet="google"' in html or "Google Wallet" in html
    assert "Apple Wallet" not in html
    landing = client.get("/").content.decode()
    assert 'id="wallets"' not in landing
