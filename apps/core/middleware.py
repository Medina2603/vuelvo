"""Edge middleware: real client IP behind the host's proxy, and extra security headers."""

from django.conf import settings


def client_ip(meta) -> str:
    """Best-effort real client IP.

    Behind Cloudflare (CLIENT_IP_HEADER=CF-Connecting-IP) the edge overwrites that header,
    so it can be trusted. Otherwise the host's proxy appends the address it saw to
    X-Forwarded-For; we count TRUSTED_PROXY_HOPS entries from the right, so a value a
    client puts at the start of the header cannot be used to dodge rate limits.
    """
    header = settings.CLIENT_IP_HEADER
    if header:
        value = meta.get("HTTP_" + header.upper().replace("-", "_"), "").strip()
        if value:
            return value
    forwarded = [p.strip() for p in meta.get("HTTP_X_FORWARDED_FOR", "").split(",") if p.strip()]
    hops = settings.TRUSTED_PROXY_HOPS
    if forwarded and hops > 0:
        return forwarded[-min(hops, len(forwarded))]
    return meta.get("REMOTE_ADDR", "")


class RealClientIPMiddleware:
    """Replace REMOTE_ADDR with the real client IP (rate limits and logs use it)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        ip = client_ip(request.META)
        if ip:
            request.META["REMOTE_ADDR"] = ip
        return self.get_response(request)


class SecurityHeadersMiddleware:
    """Headers Django does not set by itself."""

    PERMISSIONS = (
        "camera=(self), microphone=(), geolocation=(), payment=(), usb=(), interest-cohort=()"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("Permissions-Policy", self.PERMISSIONS)
        response.setdefault("X-Permitted-Cross-Domain-Policies", "none")
        return response
