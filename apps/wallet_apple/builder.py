"""Build and sign Apple Wallet storeCard passes (.pkpass)."""

import hashlib
import io
import json
import zipfile

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.serialization import Encoding, pkcs7
from django.conf import settings

from apps.core.colors import rgb_css
from apps.programs.images import logo_png, square_icon, strip_for_member

from .credentials import AppleCredentials, load_credentials


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def status_message(member) -> str:
    """Text shown on the lock screen when the pass changes (see DECISIONES §8)."""
    program = member.program
    if not member.is_active:
        return "Esta tarjeta fue desactivada."
    last = member.events.order_by("-created_at").first()
    if last and last.kind == "redeem" and member.rewards_available == 0:
        return "Canjeaste tu premio. ¡A empezar de nuevo!"
    if member.rewards_available:
        return f"¡Ganaste {program.reward_title}! Muéstralo en caja"
    missing = member.stamps_missing
    verb = "Te falta" if missing == 1 else "Te faltan"
    return f"{verb} {_plural(missing, 'sello', 'sellos')} para {program.reward_title}"


def build_pass_json(member) -> dict:
    program = member.program
    business = member.business
    back = [
        {
            "key": "status",
            "label": "ESTADO",
            "value": status_message(member),
            "changeMessage": "%@",
        },
        {
            "key": "reward_detail",
            "label": "RECOMPENSA",
            "value": program.goal_phrase
            + (f". {program.reward_description}" if program.reward_description else ""),
        },
        {
            "key": "card",
            "label": "TU TARJETA EN LÍNEA",
            "value": member.card_url(),
            "attributedValue": f"<a href='{member.card_url()}'>Abrir tarjeta</a>",
        },
    ]
    if business.address:
        addr = ", ".join(x for x in [business.address, business.city] if x)
        back.append({"key": "address", "label": "DIRECCIÓN", "value": addr})
    if business.phone:
        back.append({"key": "phone", "label": "TELÉFONO", "value": business.phone})
    if business.instagram_handle:
        back.append(
            {"key": "instagram", "label": "INSTAGRAM", "value": f"@{business.instagram_handle}"}
        )
    if program.terms:
        back.append({"key": "terms", "label": "TÉRMINOS Y CONDICIONES", "value": program.terms})

    data = {
        "formatVersion": 1,
        "passTypeIdentifier": settings.APPLE_PASS_TYPE_ID,
        "teamIdentifier": settings.APPLE_TEAM_ID,
        "serialNumber": str(member.serial_number),
        "organizationName": business.name,
        "description": f"Tarjeta de lealtad {business.name}",
        "logoText": business.name,
        "backgroundColor": rgb_css(program.background_color),
        "foregroundColor": rgb_css(program.foreground_color),
        "labelColor": rgb_css(program.label_color),
        "webServiceURL": f"{settings.SITE_URL}/wallet/apple",
        "authenticationToken": member.apple_auth_token,
        "sharingProhibited": True,
        "barcodes": [
            {
                "format": "PKBarcodeFormatQR",
                "message": member.qr_message,
                "messageEncoding": "iso-8859-1",
                "altText": member.short_code,
            }
        ],
        "storeCard": {
            "headerFields": [
                {
                    "key": "stamps",
                    "label": "SELLOS",
                    "value": member.progress_label,
                    "textAlignment": "PKTextAlignmentRight",
                }
            ],
            "secondaryFields": [
                {"key": "reward", "label": "RECOMPENSA", "value": program.reward_title},
                {"key": "missing", "label": "TE FALTAN", "value": member.missing_label},
                {
                    "key": "member",
                    "label": "MIEMBRO",
                    "value": member.name,
                    "textAlignment": "PKTextAlignmentRight",
                },
            ],
            "auxiliaryFields": [
                {"key": "visits", "label": "VISITAS", "value": member.total_visits}
            ],
            "backFields": back,
        },
    }
    if not member.is_active:
        data["voided"] = True
    return data


def pass_files(member) -> dict[str, bytes]:
    program = member.program
    files = {
        "pass.json": json.dumps(build_pass_json(member), ensure_ascii=False).encode("utf-8"),
        "strip.png": strip_for_member(member, 1),
        "strip@2x.png": strip_for_member(member, 2),
        "strip@3x.png": strip_for_member(member, 3),
        "icon.png": square_icon(program, 29),
        "icon@2x.png": square_icon(program, 58),
        "icon@3x.png": square_icon(program, 87),
    }
    logo1 = logo_png(member.business, 160, 50)
    if logo1:
        files["logo.png"] = logo1
        files["logo@2x.png"] = logo_png(member.business, 320, 100)
        files["logo@3x.png"] = logo_png(member.business, 480, 150)
    return files


def build_manifest(files: dict[str, bytes]) -> bytes:
    manifest = {name: hashlib.sha1(data).hexdigest() for name, data in files.items()}
    return json.dumps(manifest, sort_keys=True).encode()


def sign_manifest(manifest: bytes, creds: AppleCredentials) -> bytes:
    """Detached PKCS#7 signature (DER) including the WWDR intermediate certificate."""
    return (
        pkcs7.PKCS7SignatureBuilder()
        .set_data(manifest)
        .add_signer(creds.certificate, creds.private_key, hashes.SHA256())
        .add_certificate(creds.wwdr)
        .sign(Encoding.DER, [pkcs7.PKCS7Options.DetachedSignature, pkcs7.PKCS7Options.Binary])
    )


def build_pkpass(member, creds: AppleCredentials | None = None) -> bytes:
    creds = creds or load_credentials()
    files = pass_files(member)
    manifest = build_manifest(files)
    signature = sign_manifest(manifest, creds)
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in files.items():
            zf.writestr(name, data)
        zf.writestr("manifest.json", manifest)
        zf.writestr("signature", signature)
    return out.getvalue()
