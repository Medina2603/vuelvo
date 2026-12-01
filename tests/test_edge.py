import pytest
from django.urls import reverse

from apps.core.middleware import client_ip

RENDER_XFF = "6.6.6.6,181.63.25.129, 172.64.208.50, 10.28.179.5"


@pytest.fixture
def render_like(settings):
    settings.CLIENT_IP_HEADER = "CF-Connecting-IP"
    settings.TRUSTED_PROXY_HOPS = 3
    return settings


def test_uses_cloudflare_header_on_render(render_like):
    meta = {
        "REMOTE_ADDR": "127.0.0.1",
        "HTTP_X_FORWARDED_FOR": RENDER_XFF,
        "HTTP_CF_CONNECTING_IP": "181.63.25.129",
    }
    assert client_ip(meta) == "181.63.25.129"


def test_falls_back_to_trusted_hops_ignoring_spoofed_prefix(render_like):
    meta = {"REMOTE_ADDR": "127.0.0.1", "HTTP_X_FORWARDED_FOR": RENDER_XFF}
    assert client_ip(meta) == "181.63.25.129"


def test_local_without_proxy_keeps_remote_addr(settings):
    settings.CLIENT_IP_HEADER = ""
    settings.TRUSTED_PROXY_HOPS = 0
    meta = {"REMOTE_ADDR": "10.0.0.7", "HTTP_X_FORWARDED_FOR": "6.6.6.6"}
    assert client_ip(meta) == "10.0.0.7"


def test_rate_limit_is_per_real_client_not_shared(client, db, render_like, business):
    """Two visitors behind the same proxy address must not share one rate-limit bucket."""
    url = reverse("members:join", args=[business.slug])

    def post(ip, n):
        return [
            client.post(
                url,
                {"name": "x"},
                REMOTE_ADDR="127.0.0.1",
                HTTP_CF_CONNECTING_IP=ip,
            ).status_code
            for _ in range(n)
        ]

    first = post("1.1.1.1", 12)
    assert 429 in first or 403 in first  # one abusive client gets limited
    assert post("2.2.2.2", 1)[0] not in (429, 403)  # another client is unaffected


def test_security_headers(client, db):
    r = client.get("/")
    assert "camera=(self)" in r["Permissions-Policy"]
    assert r["X-Content-Type-Options"] == "nosniff"
    assert r["X-Frame-Options"] == "DENY"


@pytest.fixture
def moved_to_own_domain(settings):
    settings.ALLOWED_HOSTS = ["vuelvo.onrender.com", "vuelvoclub.com"]
    settings.SITE_URL = "https://vuelvoclub.com"
    settings.CANONICAL_REDIRECT_HOSTS = ["vuelvo.onrender.com"]
    return settings


def test_old_render_host_redirects_to_own_domain(client, db, moved_to_own_domain):
    response = client.get("/precios/?ref=x", HTTP_HOST="vuelvo.onrender.com")
    assert response.status_code == 301
    assert response["Location"] == "https://vuelvoclub.com/precios/?ref=x"


def test_old_render_host_keeps_post_method(client, db, moved_to_own_domain):
    response = client.post("/pagos/wompi/eventos/", HTTP_HOST="vuelvo.onrender.com")
    assert response.status_code == 308
    assert response["Location"] == "https://vuelvoclub.com/pagos/wompi/eventos/"


def test_health_and_cron_stay_on_render_host(client, db, moved_to_own_domain):
    assert client.get("/health/", HTTP_HOST="vuelvo.onrender.com").status_code == 200
    assert client.get("/cron/", HTTP_HOST="vuelvo.onrender.com").status_code != 301


def test_own_domain_is_not_redirected(client, db, moved_to_own_domain):
    assert client.get("/health/", HTTP_HOST="vuelvoclub.com").status_code == 200
    assert client.get("/", HTTP_HOST="vuelvoclub.com").status_code == 200
