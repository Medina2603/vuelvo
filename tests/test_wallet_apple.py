import io
import json
import shutil
import subprocess
import zipfile
from email.utils import formatdate
from unittest import mock

import pytest
from cryptography import x509
from cryptography.hazmat.primitives.serialization import pkcs7
from django.urls import reverse

from apps.members.tokens import card_token
from apps.stamps.services import add_stamps, redeem_reward
from apps.wallet_apple.builder import build_pass_json, build_pkpass, status_message
from apps.wallet_apple.models import AppleDeviceRegistration

from .certs import make_apple_test_credentials

PASS_TYPE = "pass.test.selloclub"


@pytest.fixture(scope="session")
def apple_creds():
    return make_apple_test_credentials()


@pytest.fixture
def apple(settings, apple_creds):
    cert, key, wwdr = apple_creds
    settings.APPLE_WALLET_ENABLED = True
    settings.APPLE_PASS_TYPE_ID = PASS_TYPE
    settings.APPLE_TEAM_ID = "TEAM123456"
    settings.APPLE_PASS_CERT = cert
    settings.APPLE_PASS_KEY = key
    settings.APPLE_WWDR_CERT = wwdr
    settings.APPLE_PASS_KEY_PASSWORD = None
    return settings


def unzip(data):
    return {
        n: z
        for n, z in (
            (i, zipfile.ZipFile(io.BytesIO(data)).read(i))
            for i in zipfile.ZipFile(io.BytesIO(data)).namelist()
        )
    }


def test_pass_json_structure(apple, member):
    member.current_stamps = 7
    member.total_visits = 7
    data = build_pass_json(member)
    assert data["formatVersion"] == 1
    assert data["passTypeIdentifier"] == PASS_TYPE
    assert data["serialNumber"] == str(member.serial_number)
    assert data["authenticationToken"] == member.apple_auth_token
    assert data["webServiceURL"] == "https://testserver.example/wallet/apple"
    assert data["backgroundColor"].startswith("rgb(")
    assert data["barcodes"][0] == {
        "format": "PKBarcodeFormatQR",
        "message": f"SC1:{member.short_code}",
        "messageEncoding": "iso-8859-1",
        "altText": member.short_code,
    }
    card = data["storeCard"]
    assert card["headerFields"][0]["value"] == "7/8"
    secondary = {f["key"]: f["value"] for f in card["secondaryFields"]}
    assert secondary == {
        "reward": "Un pan dulce gratis",
        "missing": "1 sello",
        "member": member.name,
    }
    assert card["auxiliaryFields"][0]["value"] == 7
    status = card["backFields"][0]
    assert status["changeMessage"] == "%@"
    assert status["value"] == "Te falta 1 sello para Un pan dulce gratis"


def test_status_messages(apple, member, program):
    program.stamp_cooldown_minutes = 0
    program.save()
    member.current_stamps = 7
    member.save()
    add_stamps(member)
    member.refresh_from_db()
    assert status_message(member) == "¡Ganaste Un pan dulce gratis! Muéstralo en caja"
    redeem_reward(member)
    member.refresh_from_db()
    assert status_message(member) == "Canjeaste tu premio. ¡A empezar de nuevo!"


def test_pkpass_manifest_and_signature(apple, apple_creds, member, tmp_path):
    files = unzip(build_pkpass(member))
    for name in [
        "pass.json",
        "manifest.json",
        "signature",
        "strip.png",
        "strip@2x.png",
        "strip@3x.png",
        "icon.png",
        "icon@2x.png",
        "icon@3x.png",
    ]:
        assert name in files
    manifest = json.loads(files["manifest.json"])
    import hashlib

    for name, digest in manifest.items():
        assert hashlib.sha1(files[name]).hexdigest() == digest
    assert set(manifest) == set(files) - {"manifest.json", "signature"}

    certs = pkcs7.load_der_pkcs7_certificates(files["signature"])
    subjects = {c.subject.rfc4514_string() for c in certs}
    assert "CN=Pass Type ID: pass.test.selloclub" in subjects
    assert "CN=Test WWDR CA" in subjects

    openssl = shutil.which("openssl")
    if not openssl:
        pytest.skip("openssl no disponible para verificar la firma")
    (tmp_path / "manifest.json").write_bytes(files["manifest.json"])
    (tmp_path / "signature").write_bytes(files["signature"])
    (tmp_path / "ca.pem").write_bytes(apple_creds[2])
    result = subprocess.run(
        [
            openssl,
            "smime",
            "-verify",
            "-binary",
            "-inform",
            "DER",
            "-in",
            "signature",
            "-content",
            "manifest.json",
            "-CAfile",
            "ca.pem",
            "-purpose",
            "any",
            "-out",
            "/dev/null",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    # Tampering breaks the signature
    (tmp_path / "manifest.json").write_bytes(files["manifest.json"] + b" ")
    tampered = subprocess.run(
        [
            openssl,
            "smime",
            "-verify",
            "-binary",
            "-inform",
            "DER",
            "-in",
            "signature",
            "-content",
            "manifest.json",
            "-CAfile",
            "ca.pem",
            "-purpose",
            "any",
            "-out",
            "/dev/null",
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert tampered.returncode != 0


def test_strip_dimensions_in_pass(apple, member):
    from PIL import Image

    files = unzip(build_pkpass(member))
    assert Image.open(io.BytesIO(files["strip@2x.png"])).size == (750, 246)
    assert Image.open(io.BytesIO(files["icon@3x.png"])).size == (87, 87)


def test_download_requires_token(apple, client, member):
    url = reverse("wallet_apple:download", args=[member.serial_number])
    assert client.get(url).status_code == 404
    response = client.get(f"{url}?t={card_token(member)}")
    assert response.status_code == 200
    assert response["Content-Type"] == "application/vnd.apple.pkpass"
    assert "tarjeta.pkpass" in response["Content-Disposition"]


def test_download_disabled_404(client, member):
    url = reverse("wallet_apple:download", args=[member.serial_number])
    assert client.get(f"{url}?t={card_token(member)}").status_code == 404


def auth(member, token=None):
    return {"HTTP_AUTHORIZATION": f"ApplePass {token or member.apple_auth_token}"}


def reg_url(member, device="dev1", pass_type=PASS_TYPE):
    return f"/wallet/apple/v1/devices/{device}/registrations/{pass_type}/{member.serial_number}"


def test_register_device(apple, client, member):
    body = json.dumps({"pushToken": "tok123"})
    r = client.post(reg_url(member), body, content_type="application/json", **auth(member))
    assert r.status_code == 201
    r = client.post(reg_url(member), body, content_type="application/json", **auth(member))
    assert r.status_code == 200
    assert AppleDeviceRegistration.objects.count() == 1


def test_register_bad_token_401(apple, client, member):
    body = json.dumps({"pushToken": "tok123"})
    r = client.post(reg_url(member), body, content_type="application/json", **auth(member, "x"))
    assert r.status_code == 401
    r = client.post(reg_url(member), body, content_type="application/json")
    assert r.status_code == 401
    r = client.post(
        reg_url(member, pass_type="pass.other"),
        body,
        content_type="application/json",
        **auth(member),
    )
    assert r.status_code == 401
    assert not AppleDeviceRegistration.objects.exists()


def test_unregister_device(apple, client, member):
    AppleDeviceRegistration.objects.create(
        device_library_identifier="dev1", push_token="t", member=member
    )
    assert client.delete(reg_url(member), **auth(member)).status_code == 200
    assert not AppleDeviceRegistration.objects.exists()


def test_serials_for_device(apple, client, member, other_member):
    AppleDeviceRegistration.objects.create(
        device_library_identifier="dev1", push_token="t", member=member
    )
    url = f"/wallet/apple/v1/devices/dev1/registrations/{PASS_TYPE}"
    data = client.get(url).json()
    assert data["serialNumbers"] == [str(member.serial_number)]
    tag = data["lastUpdated"]
    assert client.get(f"{url}?passesUpdatedSince={tag}").status_code == 204
    assert (
        client.get("/wallet/apple/v1/devices/unknown/registrations/" + PASS_TYPE).status_code == 204
    )


def test_latest_pass_and_304(apple, client, member):
    url = f"/wallet/apple/v1/passes/{PASS_TYPE}/{member.serial_number}"
    assert client.get(url).status_code == 401
    r = client.get(url, **auth(member))
    assert r.status_code == 200 and r["Last-Modified"]
    ims = formatdate(member.pass_updated_at.timestamp() + 5, usegmt=True)
    assert client.get(url, HTTP_IF_MODIFIED_SINCE=ims, **auth(member)).status_code == 304


def test_log_endpoint(apple, client):
    r = client.post(
        "/wallet/apple/v1/log", json.dumps({"logs": ["hola"]}), content_type="application/json"
    )
    assert r.status_code == 200


def test_stamp_triggers_push_and_cleans_410(apple, member):
    AppleDeviceRegistration.objects.create(
        device_library_identifier="d1", push_token="alive", member=member
    )
    AppleDeviceRegistration.objects.create(
        device_library_identifier="d2", push_token="dead", member=member
    )
    sent = {}

    def fake_send(tokens, client=None):
        sent["tokens"] = tokens
        return {"alive": 200, "dead": 410}

    with mock.patch("apps.wallet_apple.apns.send_pushes", side_effect=fake_send):
        add_stamps(member)
    assert sorted(sent["tokens"]) == ["alive", "dead"]
    assert list(AppleDeviceRegistration.objects.values_list("push_token", flat=True)) == ["alive"]


def test_apns_request_shape(apple):
    import httpx

    from apps.wallet_apple.apns import send_pushes

    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    result = send_pushes(["abc"], client=client)
    assert result == {"abc": 200}
    assert seen[0].url == "https://api.push.apple.com/3/device/abc"
    assert seen[0].headers["apns-topic"] == PASS_TYPE
    assert seen[0].content == b"{}"


def test_credentials_loader_accepts_der(apple, apple_creds):
    from cryptography.hazmat.primitives.serialization import Encoding

    from apps.wallet_apple.credentials import _load

    cert_der = x509.load_pem_x509_certificate(apple_creds[0]).public_bytes(Encoding.DER)
    creds = _load(cert_der, apple_creds[1], apple_creds[2], None)
    assert creds.certificate.subject.rfc4514_string().startswith("CN=Pass Type ID")


def test_done_page_shows_apple_button(apple, client, business):
    response = client.post(
        reverse("members:join", args=[business.slug]),
        {"name": "Ana", "email": "ana@example.com", "phone": "3001112233", "consent": "on"},
    )
    assert "Agregar a Apple Wallet" in client.get(response.url).content.decode()


def test_deleted_member_pass_is_voided(apple, member):
    from apps.members.services import delete_member

    delete_member(member)
    member.refresh_from_db()
    assert build_pass_json(member)["voided"] is True
