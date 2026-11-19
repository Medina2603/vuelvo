"""Apple Wallet via WalletWallet (https://www.walletwallet.dev/docs/).

Used when there is no own Apple certificate. WalletWallet signs the pass, hosts the PassKit web
service and pushes updates to the iPhone. We keep their serial on the member and PUT changes.
"""

import colorsys
import logging

import httpx
from django.conf import settings

from apps.core.colors import hex_to_rgb

from .builder import status_message

logger = logging.getLogger(__name__)

PRESETS = {
    "red": 0,
    "orange": 28,
    "green": 130,
    "blue": 215,
    "purple": 275,
}


class WalletWalletError(Exception):
    pass


def color_preset(hex_color: str) -> str:
    """Closest WalletWallet colorPreset for the program color (free plan has no custom colors)."""
    r, g, b = (c / 255 for c in hex_to_rgb(hex_color))
    h, light, sat = colorsys.rgb_to_hls(r, g, b)
    if sat < 0.25 or light < 0.18:
        return "dark"
    hue = h * 360
    return min(PRESETS, key=lambda k: min(abs(hue - PRESETS[k]), 360 - abs(hue - PRESETS[k])))


def payload(member, pro: bool | None = None) -> dict:
    program = member.program
    business = member.business
    back = [
        {"label": "RECOMPENSA", "value": program.goal_phrase},
        {"label": "VISITAS", "value": str(member.total_visits)},
        {"label": "TU TARJETA EN LÍNEA", "value": member.card_url()},
    ]
    if business.address:
        back.append({"label": "DIRECCIÓN", "value": f"{business.address} {business.city}".strip()})
    if business.phone:
        back.append({"label": "TELÉFONO", "value": business.phone})
    if program.terms:
        back.append({"label": "TÉRMINOS", "value": program.terms[:500]})
    data = {
        "organizationName": business.name[:64],
        "description": f"Tarjeta de lealtad {business.name}"[:120],
        "logoText": business.name[:40],
        "headerFields": [{"label": "SELLOS", "value": member.progress_label}],
        "primaryFields": [{"label": "RECOMPENSA", "value": program.reward_title}],
        "secondaryFields": [
            {"label": "TE FALTAN", "value": member.missing_label},
            {"label": "MIEMBRO", "value": member.name},
        ],
        "backFields": back,
        "barcodeValue": member.qr_message,
        "barcodeFormat": "QR",
        "barcodeAltText": member.short_code,
        "notification": status_message(member)[:256],
        "sharingProhibited": True,
    }
    if settings.WALLETWALLET_PRO if pro is None else pro:
        from apps.programs.images import public_strip_url
        from apps.wallet_google.services import program_logo_url

        data["color"] = program.background_color
        data["logoURL"] = program_logo_url(program)
        data["stripURL"] = public_strip_url(program, member.stamps_in_card)
    else:
        data["colorPreset"] = color_preset(program.background_color)
    return data


def _client() -> httpx.Client:
    return httpx.Client(
        base_url=settings.WALLETWALLET_API,
        headers={"Authorization": f"Bearer {settings.WALLETWALLET_API_KEY}"},
        timeout=20,
    )


def _check(response: httpx.Response, what: str) -> httpx.Response:
    if response.status_code >= 400:
        raise WalletWalletError(f"{what}: {response.status_code} {response.text[:300]}")
    return response


def _is_plan_error(response: httpx.Response) -> bool:
    """WalletWallet rejects Pro-only fields (color, images) on the free plan."""
    return response.status_code in (400, 402, 403) and "pro" in response.text.lower()


def _send(client: httpx.Client, method: str, url: str, member) -> httpx.Response:
    """Send the branded (Pro) payload; if the plan does not allow it, retry with the basic one."""
    response = client.request(method, url, json=payload(member))
    if settings.WALLETWALLET_PRO and _is_plan_error(response):
        logger.warning("WalletWallet Pro features rejected; falling back to the basic pass")
        response = client.request(method, url, json=payload(member, pro=False))
    return response


def ensure_pass(member, client: httpx.Client | None = None) -> str:
    """Create the pass the first time and return the install page URL (shareUrl)."""
    if member.walletwallet_serial and member.walletwallet_url:
        return member.walletwallet_url
    client = client or _client()
    data = _check(_send(client, "POST", "/api/passes", member), "create pass").json()
    serial = data["serialNumber"]
    url = data.get("shareUrl") or f"https://pass.walletwallet.dev/p/{serial}"
    type(member).objects.filter(pk=member.pk).update(
        walletwallet_serial=serial, walletwallet_url=url
    )
    member.walletwallet_serial, member.walletwallet_url = serial, url
    return url


def update_pass(member, client: httpx.Client | None = None) -> bool:
    """PUT the new state; WalletWallet pushes it to the iPhone. No-op if never installed."""
    if not member.walletwallet_serial:
        return False
    client = client or _client()
    serial = member.walletwallet_serial
    if not member.is_active:
        _check(client.delete(f"/api/passes/{serial}"), "delete pass")
        return True
    _check(_send(client, "PUT", f"/api/passes/{serial}", member), "update pass")
    return True
