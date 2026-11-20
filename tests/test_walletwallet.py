import json
from unittest import mock

import httpx
import pytest
from django.urls import reverse

from apps.members.tokens import card_token
from apps.stamps.services import add_stamps
from apps.wallet_apple import walletwallet


class FakeWW:
    def __init__(self):
        self.calls = []

    def handler(self, request):
        body = json.loads(request.content) if request.content else None
        self.calls.append(
            (request.method, request.url.path, body, request.headers.get("authorization"))
        )
        if request.method == "POST":
            return httpx.Response(
                200,
                json={
                    "serialNumber": "ww-123",
                    "shareUrl": "https://pass.walletwallet.dev/p/ww-123",
                    "applePass": "",
                    "googleSaveUrl": "https://pay.google.com/x",
                },
            )
        if request.method == "PUT":
            return httpx.Response(200, json={"serialNumber": "ww-123", "unchanged": False})
        return httpx.Response(200, json={})

    def client(self):
        return httpx.Client(
            base_url="https://api.walletwallet.dev",
            headers={"Authorization": "Bearer ww_live_test"},
            transport=httpx.MockTransport(self.handler),
        )


@pytest.fixture
def ww(settings):
    settings.WALLETWALLET_ENABLED = True
    settings.WALLETWALLET_API_KEY = "ww_live_test"
    settings.WALLETWALLET_PRO = False
    fake = FakeWW()
    with mock.patch.object(walletwallet, "_client", fake.client):
        yield fake


@pytest.mark.parametrize(
    "color,preset",
    [
        ("#C8792B", "orange"),
        ("#1C6DD0", "blue"),
        ("#2E7D5B", "green"),
        ("#9F2B2B", "red"),
        ("#6C4AB6", "purple"),
        ("#1E1E24", "dark"),
        ("#FFFFFF", "dark"),
    ],
)
def test_color_preset(color, preset):
    assert walletwallet.color_preset(color) == preset


def test_payload_free_plan(ww, member):
    data = walletwallet.payload(member)
    assert data["barcodeValue"] == f"SC1:{member.short_code}"
    assert data["barcodeFormat"] == "QR"
    assert data["headerFields"][0] == {"label": "SELLOS", "value": "0/8"}
    assert data["colorPreset"] == "orange"
    assert "color" not in data and "logoURL" not in data


def test_payload_pro_sends_branding(ww, settings, member):
    settings.WALLETWALLET_PRO = True
    data = walletwallet.payload(member)
    assert data["color"] == member.program.background_color
    assert data["stripURL"].startswith("https://")


def test_install_creates_once_and_redirects(ww, client, member):
    url = reverse("wallet_apple:walletwallet_install", args=[member.serial_number])
    assert client.get(url).status_code == 404
    r = client.get(f"{url}?t={card_token(member)}")
    assert r.status_code == 302 and r.url == "https://pass.walletwallet.dev/p/ww-123"
    client.get(f"{url}?t={card_token(member)}")
    assert [c[0] for c in ww.calls] == ["POST"]
    member.refresh_from_db()
    assert member.walletwallet_serial == "ww-123"


def test_stamp_pushes_update(ww, member):
    member.walletwallet_serial = "ww-123"
    member.walletwallet_url = "https://pass.walletwallet.dev/p/ww-123"
    member.save()
    add_stamps(member)
    method, path, body, auth = ww.calls[-1]
    assert (method, path) == ("PUT", "/api/passes/ww-123")
    assert body["headerFields"][0]["value"] == "1/8"
    assert body["notification"] == "Te faltan 7 sellos para Un pan dulce gratis"
    assert auth == "Bearer ww_live_test"


def test_no_update_if_never_installed(ww, member):
    add_stamps(member)
    assert ww.calls == []


def test_delete_member_revokes_pass(ww, member):
    from apps.members.services import delete_member

    member.walletwallet_serial = "ww-123"
    member.save()
    delete_member(member)
    assert ww.calls[-1][:2] == ("DELETE", "/api/passes/ww-123")


def test_done_page_shows_apple_button_with_walletwallet(ww, client, business):
    r = client.post(
        reverse("members:join", args=[business.slug]),
        {"name": "Ana", "email": "ana@example.com", "phone": "3001112233", "consent": "on"},
    )
    html = client.get(r.url).content.decode()
    assert "Agregar a Apple Wallet" in html and "/wallet/apple/instalar/" in html


def test_walletwallet_failure_never_breaks_stamping(settings, member):
    settings.WALLETWALLET_ENABLED = True
    member.walletwallet_serial = "ww-1"
    member.save()

    def boom():
        raise httpx.ConnectError("sin red")

    with mock.patch.object(walletwallet, "_client", boom):
        add_stamps(member)
    member.refresh_from_db()
    assert member.current_stamps == 1


def test_pro_payload_falls_back_when_plan_rejects(settings, member):
    settings.WALLETWALLET_ENABLED = True
    settings.WALLETWALLET_API_KEY = "ww_live_test"
    settings.WALLETWALLET_PRO = True
    bodies = []

    def handler(request):
        body = json.loads(request.content)
        bodies.append(body)
        if "color" in body:
            return httpx.Response(400, json={"error": "color is only available on the Pro plan"})
        return httpx.Response(200, json={"serialNumber": "ww-9", "shareUrl": "https://p/ww-9"})

    client = httpx.Client(
        base_url="https://api.walletwallet.dev", transport=httpx.MockTransport(handler)
    )
    assert walletwallet.ensure_pass(member, client=client) == "https://p/ww-9"
    assert "color" in bodies[0] and "colorPreset" in bodies[1]
