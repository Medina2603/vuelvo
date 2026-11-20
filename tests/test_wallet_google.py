import json
from unittest import mock

import httpx
import pytest
from django.urls import reverse
from google.auth import jwt as google_jwt

from apps.members.tokens import card_token
from apps.stamps.services import add_stamps
from apps.wallet_google import services

from .certs import make_google_service_account

ISSUER = "3388000000012345678"


@pytest.fixture(scope="session")
def google_sa():
    return make_google_service_account()


@pytest.fixture
def google(settings, google_sa):
    settings.GOOGLE_WALLET_ENABLED = True
    settings.GOOGLE_WALLET_ISSUER_ID = ISSUER
    settings.GOOGLE_WALLET_SA_JSON = google_sa[0]
    return settings


class FakeWallet:
    """In-memory stand-in for the Wallet REST API."""

    def __init__(self, fail_messages=False):
        self.classes, self.objects, self.messages, self.calls = {}, {}, [], []
        self.fail_messages = fail_messages

    def handler(self, request: httpx.Request):
        path = request.url.path.split("/walletobjects/v1")[-1]
        body = json.loads(request.content) if request.content else None
        self.calls.append((request.method, path))
        kind, _, rest = path.strip("/").partition("/")
        store = self.classes if kind == "loyaltyClass" else self.objects
        if rest.endswith("/addMessage"):
            if self.fail_messages:
                return httpx.Response(429, json={"error": "quota"})
            self.messages.append(body)
            return httpx.Response(200, json={})
        if request.method == "GET":
            return httpx.Response(200, json=store[rest]) if rest in store else httpx.Response(404)
        if request.method == "POST":
            store[body["id"]] = body
            return httpx.Response(200, json=body)
        if request.method == "PATCH":
            if rest not in store:
                return httpx.Response(404)
            store[rest].update(body)
            return httpx.Response(200, json=store[rest])
        return httpx.Response(405)

    def client(self):
        return httpx.Client(
            base_url="https://walletobjects.googleapis.com/walletobjects/v1",
            transport=httpx.MockTransport(self.handler),
        )


@pytest.fixture
def fake_wallet(google):
    fake = FakeWallet()
    with mock.patch.object(services, "http_client", fake.client):
        yield fake


def test_ids(google, member):
    assert services.class_id(member.program) == f"{ISSUER}.program_{member.program.pk.hex}"
    assert services.object_id(member) == f"{ISSUER}.member_{member.serial_number.hex}"


def test_object_payload(google, member):
    member.current_stamps = 7
    data = services.object_payload(member)
    assert data["state"] == "ACTIVE"
    assert data["accountId"] == member.short_code
    assert data["loyaltyPoints"]["balance"]["string"] == "7/8"
    assert data["barcode"] == {
        "type": "QR_CODE",
        "value": f"SC1:{member.short_code}",
        "alternateText": member.short_code,
    }
    assert data["heroImage"]["sourceUri"]["uri"].startswith("https://")
    assert data["linksModuleData"]["uris"][0]["uri"] == member.card_url()


def test_class_payload(google, program):
    data = services.class_payload(program)
    assert data["reviewStatus"] == "UNDER_REVIEW"
    assert data["hexBackgroundColor"] == program.background_color
    assert data["programLogo"]["sourceUri"]["uri"].startswith("https://")


def test_upsert_class_inserts_then_patches(fake_wallet, program):
    services.upsert_class(program)
    services.upsert_class(program)
    methods = [m for m, _ in fake_wallet.calls]
    assert methods == ["GET", "POST", "GET", "PATCH"]
    program.refresh_from_db()
    assert program.google_class_id == services.class_id(program)


def test_stamp_patches_object_and_notifies_on_reward(fake_wallet, member, program):
    program.stamp_cooldown_minutes = 0
    program.save()
    add_stamps(member)  # creates class + object
    oid = services.object_id(member)
    assert fake_wallet.objects[oid]["loyaltyPoints"]["balance"]["string"] == "1/8"
    member.refresh_from_db()
    member.current_stamps = 7
    member.save()
    add_stamps(member)
    assert fake_wallet.objects[oid]["loyaltyPoints"]["balance"]["string"] == "8/8"
    assert fake_wallet.messages[0]["message"]["messageType"] == "TEXT_AND_NOTIFY"
    member.refresh_from_db()
    assert member.google_object_id == oid


def test_message_failure_still_updates(google, member):
    fake = FakeWallet(fail_messages=True)
    member.current_stamps = 7
    member.save()
    with mock.patch.object(services, "http_client", fake.client):
        add_stamps(member)
    assert fake.objects[services.object_id(member)]["secondaryLoyaltyPoints"]["balance"]["int"] == 1


def test_save_jwt_decodes_with_public_key(google, google_sa, member):
    import base64

    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import padding

    token = services.save_jwt(member)
    header_b64, claims_b64, sig_b64 = token.split(".")
    pad = lambda s: s + "=" * (-len(s) % 4)  # noqa: E731
    public_key = serialization.load_pem_public_key(google_sa[1])
    # Raises InvalidSignature if the JWT was not signed with the service account key.
    public_key.verify(
        base64.urlsafe_b64decode(pad(sig_b64)),
        f"{header_b64}.{claims_b64}".encode(),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    assert json.loads(base64.urlsafe_b64decode(pad(header_b64)))["alg"] == "RS256"
    claims = google_jwt.decode(token, verify=False)
    assert claims["aud"] == "google"
    assert claims["typ"] == "savetowallet"
    assert claims["iss"] == "wallet@selloclub-test.iam.gserviceaccount.com"
    assert claims["origins"] == ["https://testserver.example"]
    obj = claims["payload"]["loyaltyObjects"][0]
    assert obj["id"] == services.object_id(member)


def test_save_view_redirects_to_google(google, client, member):
    url = reverse("wallet_google:save", args=[member.serial_number])
    assert client.get(url).status_code == 404
    response = client.get(f"{url}?t={card_token(member)}")
    assert response.status_code == 302
    assert response.url.startswith("https://pay.google.com/gp/v/save/")


def test_save_view_disabled(client, member):
    url = reverse("wallet_google:save", args=[member.serial_number])
    assert client.get(f"{url}?t={card_token(member)}").status_code == 404


def test_google_failure_never_breaks_stamping(google, member):
    def boom():
        raise httpx.ConnectError("sin red")

    with mock.patch.object(services, "http_client", boom):
        add_stamps(member)
    member.refresh_from_db()
    assert member.current_stamps == 1


def test_editor_save_upserts_class(fake_wallet, owner_client, program):
    from .test_programs import form_data

    owner_client.post(reverse("programs:editor"), form_data(program, reward_title="Combo"))
    assert any(path.startswith("/loyaltyClass") for _, path in fake_wallet.calls)


def test_platform_google_sync_button(fake_wallet, client, business):
    from django.urls import reverse

    from apps.accounts.models import User

    staff = User.objects.create_user("yo@vuelvo.co", "clave-larga-123", is_staff=True)
    client.force_login(staff)
    r = client.post(reverse("platform:google_sync", args=[business.id]), follow=True)
    assert "Listo: la tarjeta de Google Wallet existe" in r.content.decode()
    assert any(m == "POST" for m, _ in fake_wallet.calls)
