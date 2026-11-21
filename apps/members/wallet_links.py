from django.conf import settings
from django.urls import reverse

from .tokens import card_token


def wallet_links(member) -> dict:
    """Absolute URLs for the 'Add to Wallet' buttons (None when that wallet is disabled)."""
    token = card_token(member)
    apple = google = None
    if not settings.WALLETS_VISIBLE:
        return {"apple_url": None, "google_url": None}
    if settings.APPLE_WALLET_ENABLED:
        apple = settings.SITE_URL + reverse("wallet_apple:download", args=[member.serial_number])
        apple += f"?t={token}"
    elif settings.WALLETWALLET_ENABLED:
        apple = settings.SITE_URL + reverse(
            "wallet_apple:walletwallet_install", args=[member.serial_number]
        )
        apple += f"?t={token}"
    if settings.GOOGLE_WALLET_ENABLED:
        google = settings.SITE_URL + reverse("wallet_google:save", args=[member.serial_number])
        google += f"?t={token}"
    return {"apple_url": apple, "google_url": google}
