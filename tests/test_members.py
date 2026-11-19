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
    assert "Junta <strong>8 sellos</strong>" in html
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


def test_join_welcome_stamps(client, business):
    business.program.welcome_stamps = 2
    business.program.save()
    client.post(reverse("members:join", args=[business.slug]), join_data())
    member = Member.objects.get()
    assert member.current_stamps == 2
    assert CardEvent.objects.get(member=member).kind == "welcome"


def test_duplicate_email_does_not_duplicate_and_resends(client, business):
    url = reverse("members:join", args=[business.slug])
    client.post(url, join_data())
    mail.outbox.clear()
    response = client.post(url, join_data(email="LAURA@example.com", name="Otra"))
    assert response.status_code == 200
    assert "Ya eres parte del club" in response.content.decode()
    assert Member.objects.count() == 1
    assert len(mail.outbox) == 1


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
        client.post(url, join_data(email=f"p{i}@example.com"))
    response = client.post(url, join_data(email="extra@example.com"))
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
