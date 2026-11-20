import io

import pytest
from django.urls import reverse
from PIL import Image

from apps.public.poster import SIZES, poster_pdf, social_png


@pytest.mark.parametrize("size", list(SIZES))
def test_poster_pdf_generates(business, size):
    pdf = poster_pdf(business, size)
    assert pdf.startswith(b"%PDF")
    assert len(pdf) > 2000


def test_poster_with_logo(business):
    buf = io.BytesIO()
    Image.new("RGBA", (300, 120), (200, 30, 30, 255)).save(buf, "PNG")
    from django.core.files.uploadedfile import SimpleUploadedFile

    business.logo = SimpleUploadedFile("logo.png", buf.getvalue(), content_type="image/png")
    business.save()
    assert poster_pdf(business, "carta").startswith(b"%PDF")
    assert Image.open(io.BytesIO(social_png(business))).size == (1080, 1080)


def test_social_png(business):
    img = Image.open(io.BytesIO(social_png(business)))
    assert img.size == (1080, 1080)


def test_publish_page(owner_client, business):
    html = owner_client.get(reverse("programs:publish")).content.decode()
    assert f"/u/{business.slug}/" in html


@pytest.mark.parametrize("size", list(SIZES))
def test_poster_download_view(owner_client, size):
    response = owner_client.get(reverse("programs:poster", args=[size]))
    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"


def test_poster_bad_size(owner_client):
    assert owner_client.get(reverse("programs:poster", args=["a4x"])).status_code == 400


@pytest.mark.parametrize("fmt,ctype", [("png", "image/png"), ("svg", "image/svg+xml")])
def test_qr_downloads(owner_client, fmt, ctype):
    response = owner_client.get(reverse("programs:qr", args=[fmt]))
    assert response.status_code == 200 and response["Content-Type"] == ctype


def test_staff_cannot_download_poster(staff_client):
    assert staff_client.get(reverse("programs:poster", args=["carta"])).status_code == 403


def test_qr_sticker_png(business):
    from apps.public.poster import qr_sticker_png

    img = Image.open(io.BytesIO(qr_sticker_png(business)))
    assert img.size == (1200, 1500)
