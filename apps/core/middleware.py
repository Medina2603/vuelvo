"""Edge middleware: real client IP behind the host's proxy, and extra security headers."""

from django.conf import settings
from django.http import HttpResponsePermanentRedirect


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


class CanonicalHostMiddleware:
    """Send visits on an old host (e.g. *.onrender.com) to SITE_URL, keeping path and query.

    GET/HEAD get a 301; other methods a 308 so a POST stays a POST. Health checks and
    cron are left alone because the host pings them on its own address.
    """

    EXEMPT_PREFIXES = ("/health/", "/cron/")

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        hosts = settings.CANONICAL_REDIRECT_HOSTS
        if hosts and not request.path.startswith(self.EXEMPT_PREFIXES):
            host = request.META.get("HTTP_HOST", "").split(":", 1)[0].lower()
            if host in hosts:
                url = settings.SITE_URL + request.get_full_path()
                response = HttpResponsePermanentRedirect(url)
                if request.method not in ("GET", "HEAD"):
                    response.status_code = 308
                return response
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
