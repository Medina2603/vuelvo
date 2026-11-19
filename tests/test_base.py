import pytest
from django.urls import reverse

from apps.core.colors import auto_foreground, contrast_ratio


def test_landing_renders(client, db):
    response = client.get("/")
    assert response.status_code == 200
    assert "Crea tu club gratis" in response.content.decode()


def test_health(client, db):
    assert client.get(reverse("health")).json() == {"ok": True}


def test_404_page_in_spanish(client, db):
    response = client.get("/no-existe/")
    assert response.status_code == 404
    assert "no existe" in response.content.decode()


@pytest.mark.parametrize("bg,expected", [("#FFFFFF", "#1F1A17"), ("#1F2A44", "#FFFFFF")])
def test_auto_foreground(bg, expected):
    assert auto_foreground(bg) == expected
    assert contrast_ratio(bg, expected) > 4.5
