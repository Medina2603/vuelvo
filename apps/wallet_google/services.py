"""Google Wallet loyalty integration (SPEC §7): class per program, object per member, save JWT."""

import json
import logging
import time
from functools import lru_cache

import httpx
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from google.auth import crypt
from google.auth import jwt as google_jwt
from google.oauth2 import service_account

from apps.programs.images import public_strip_url, square_icon

logger = logging.getLogger(__name__)

SCOPE = "https://www.googleapis.com/auth/wallet_object.issuer"
SAVE_URL = "https://pay.google.com/gp/v/save/"


class GoogleWalletError(Exception):
    pass


@lru_cache(maxsize=2)
def _sa_info(raw: bytes) -> dict:
    return json.loads(raw)


def service_account_info() -> dict:
    if not settings.GOOGLE_WALLET_ENABLED:
        raise GoogleWalletError("Google Wallet no está configurado.")
    return _sa_info(settings.GOOGLE_WALLET_SA_JSON)


def credentials():
    return service_account.Credentials.from_service_account_info(
        service_account_info(), scopes=[SCOPE]
    )


def http_client() -> httpx.Client:
    """Authenticated client for the Wallet REST API. Tests replace this function."""
    from google.auth.transport.requests import Request

    creds = credentials()
    creds.refresh(Request())
    return httpx.Client(
        base_url=settings.GOOGLE_WALLET_API,
        headers={"Authorization": f"Bearer {creds.token}"},
        timeout=15,
    )


def class_id(program) -> str:
    return f"{settings.GOOGLE_WALLET_ISSUER_ID}.program_{program.pk.hex}"


def object_id(member) -> str:
    return f"{settings.GOOGLE_WALLET_ISSUER_ID}.member_{member.serial_number.hex}"


def _absolute(url: str) -> str:
    return url if url.startswith("http") else settings.SITE_URL + url


def program_logo_url(program) -> str:
    """Public HTTPS URL of the logo. Falls back to a generated icon when the business has none."""
    business = program.business
    if business.logo:
        return _absolute(business.logo.url)
    name = f"logos/auto/{program.pk.hex}-{program.design_version}.png"
    if not default_storage.exists(name):
        default_storage.save(name, ContentFile(square_icon(program, 660)))
    return _absolute(default_storage.url(name))


def class_payload(program) -> dict:
    business = program.business
    return {
        "id": class_id(program),
        "issuerName": business.name[:60],
        "programName": program.name[:60],
        "programLogo": {
            "sourceUri": {"uri": program_logo_url(program)},
            "contentDescription": {
                "defaultValue": {"language": "es-CO", "value": f"Logo de {business.name}"}
            },
        },
        "hexBackgroundColor": program.background_color,
        "reviewStatus": "UNDER_REVIEW",
        "countryCode": "CO",
        "localizedIssuerName": {"defaultValue": {"language": "es-CO", "value": business.name[:60]}},
    }


def object_payload(member) -> dict:
    program = member.program
    return {
        "id": object_id(member),
        "classId": class_id(program),
        "state": "ACTIVE" if member.is_active else "INACTIVE",
        "accountId": member.short_code,
        "accountName": member.name,
        "loyaltyPoints": {"label": "Sellos", "balance": {"string": member.progress_label}},
        "secondaryLoyaltyPoints": {
            "label": "Premios",
            "balance": {"int": member.rewards_available},
        },
        "barcode": {
            "type": "QR_CODE",
            "value": member.qr_message,
            "alternateText": member.short_code,
        },
        "heroImage": {
            "sourceUri": {"uri": public_strip_url(program, member.stamps_in_card)},
            "contentDescription": {
                "defaultValue": {"language": "es-CO", "value": f"{member.progress_label} sellos"}
            },
        },
        "textModulesData": [
            {"id": "reward", "header": "Recompensa", "body": program.goal_phrase},
            {"id": "missing", "header": "Te faltan", "body": member.missing_label},
            {"id": "visits", "header": "Visitas", "body": str(member.total_visits)},
        ],
        "linksModuleData": {
            "uris": [
                {"id": "card", "uri": member.card_url(), "description": "Ver mi tarjeta en línea"}
            ]
        },
    }


def _check(response: httpx.Response, what: str):
    if response.status_code >= 400:
        raise GoogleWalletError(f"{what}: {response.status_code} {response.text[:300]}")
    return response


def upsert_class(program, client: httpx.Client | None = None) -> str:
    client = client or http_client()
    cid = class_id(program)
    payload = class_payload(program)
    existing = client.get(f"/loyaltyClass/{cid}")
    if existing.status_code == 404:
        _check(client.post("/loyaltyClass", json=payload), "insert class")
    else:
        _check(existing, "get class")
        _check(client.patch(f"/loyaltyClass/{cid}", json=payload), "patch class")
    if program.google_class_id != cid:
        type(program).objects.filter(pk=program.pk).update(google_class_id=cid)
        program.google_class_id = cid
    return cid


def sync_member_object(member, notify_reward: bool = False, client: httpx.Client | None = None):
    """PATCH the member's object (insert if missing). Notifies on reward when allowed."""
    client = client or http_client()
    program = member.program
    if not program.google_class_id:
        upsert_class(program, client=client)
    oid = object_id(member)
    payload = object_payload(member)
    response = client.patch(f"/loyaltyObject/{oid}", json=payload)
    if response.status_code == 404:
        _check(client.post("/loyaltyObject", json=payload), "insert object")
    else:
        _check(response, "patch object")
    if member.google_object_id != oid:
        type(member).objects.filter(pk=member.pk).update(google_object_id=oid)
        member.google_object_id = oid
    if notify_reward:
        message = {
            "message": {
                "id": f"reward-{member.rewards_earned}-{int(time.time())}",
                "header": f"¡Ganaste {program.reward_title}!",
                "body": "Muéstralo en caja para reclamarlo.",
                "messageType": "TEXT_AND_NOTIFY",
            }
        }
        try:
            _check(client.post(f"/loyaltyObject/{oid}/addMessage", json=message), "addMessage")
        except GoogleWalletError:
            # Google limits notifications per object; the PATCH above already updated the pass.
            logger.warning("Google addMessage rejected for %s", oid, exc_info=True)
    return oid


def save_jwt(member) -> str:
    info = service_account_info()
    signer = crypt.RSASigner.from_service_account_info(info)
    claims = {
        "iss": info["client_email"],
        "aud": "google",
        "typ": "savetowallet",
        "iat": int(time.time()),
        "origins": [settings.SITE_URL],
        "payload": {
            "loyaltyClasses": [class_payload(member.program)],
            "loyaltyObjects": [object_payload(member)],
        },
    }
    return google_jwt.encode(signer, claims).decode()


def save_url(member) -> str:
    return SAVE_URL + save_jwt(member)
