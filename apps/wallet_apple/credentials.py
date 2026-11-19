"""Load the Pass Type ID certificate, private key and Apple WWDR intermediate from settings."""

import os
import tempfile
from dataclasses import dataclass
from functools import lru_cache

from cryptography import x509
from cryptography.hazmat.primitives import serialization
from django.conf import settings


@dataclass(frozen=True)
class AppleCredentials:
    certificate: x509.Certificate
    private_key: object
    wwdr: x509.Certificate
    cert_pem: bytes
    key_pem: bytes


def _load_cert(data: bytes) -> x509.Certificate:
    if b"-----BEGIN" in data:
        return x509.load_pem_x509_certificate(data)
    return x509.load_der_x509_certificate(data)


def _load_key(data: bytes, password: str | None):
    pwd = password.encode() if password else None
    if b"-----BEGIN" in data:
        return serialization.load_pem_private_key(data, password=pwd)
    return serialization.load_der_private_key(data, password=pwd)


def load_credentials() -> AppleCredentials:
    if not settings.APPLE_WALLET_ENABLED:
        raise RuntimeError("Apple Wallet no está configurado.")
    return _load(
        settings.APPLE_PASS_CERT,
        settings.APPLE_PASS_KEY,
        settings.APPLE_WWDR_CERT,
        settings.APPLE_PASS_KEY_PASSWORD,
    )


@lru_cache(maxsize=4)
def _load(cert: bytes, key: bytes, wwdr: bytes, password: str | None) -> AppleCredentials:
    certificate = _load_cert(cert)
    private_key = _load_key(key, password)
    return AppleCredentials(
        certificate=certificate,
        private_key=private_key,
        wwdr=_load_cert(wwdr),
        cert_pem=certificate.public_bytes(serialization.Encoding.PEM),
        key_pem=private_key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.PKCS8,
            serialization.NoEncryption(),
        ),
    )


@lru_cache(maxsize=4)
def _pem_files(cert_pem: bytes, key_pem: bytes) -> tuple[str, str]:
    """Write cert/key to private temp files (TLS client auth needs file paths)."""
    folder = tempfile.mkdtemp(prefix="selloclub-apns-")
    cert_path = os.path.join(folder, "cert.pem")
    key_path = os.path.join(folder, "key.pem")
    for path, data in ((cert_path, cert_pem), (key_path, key_pem)):
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
    return cert_path, key_path


def pem_files(creds: AppleCredentials) -> tuple[str, str]:
    return _pem_files(creds.cert_pem, creds.key_pem)
