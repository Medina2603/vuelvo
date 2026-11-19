"""Apple Push Notification service for Wallet passes (HTTP/2, certificate auth)."""

import logging
import ssl

import httpx
from django.conf import settings

from .credentials import load_credentials, pem_files

logger = logging.getLogger(__name__)


def _client() -> httpx.Client:
    creds = load_credentials()
    cert_path, key_path = pem_files(creds)
    context = ssl.create_default_context()
    context.load_cert_chain(cert_path, key_path)
    return httpx.Client(http2=True, verify=context, timeout=10)


def send_pushes(push_tokens: list[str], client: httpx.Client | None = None) -> dict[str, int]:
    """Send an empty push to each device token. Returns {token: status_code}."""
    results: dict[str, int] = {}
    if not push_tokens:
        return results
    own = client is None
    client = client or _client()
    try:
        for token in push_tokens:
            try:
                response = client.post(
                    f"{settings.APPLE_APNS_URL}/3/device/{token}",
                    headers={"apns-topic": settings.APPLE_PASS_TYPE_ID},
                    content=b"{}",
                )
                results[token] = response.status_code
                if response.status_code not in (200, 410):
                    logger.warning(
                        "APNs %s for token %s: %s",
                        response.status_code,
                        token[:8],
                        response.text[:200],
                    )
            except httpx.HTTPError:
                logger.exception("APNs request failed")
                results[token] = 0
    finally:
        if own:
            client.close()
    return results
