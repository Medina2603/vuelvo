from django.core.files.base import ContentFile
from django.test import override_settings
from django.urls import reverse

from apps.core.models import StoredFile
from apps.core.storage import DatabaseStorage


def test_database_storage_roundtrip(db):
    storage = DatabaseStorage()
    name = storage.save("logos/test.png", ContentFile(b"\x89PNG data"))
    assert name == "logos/test.png"
    assert storage.exists(name)
    assert storage.size(name) == 9
    assert storage.open(name).read() == b"\x89PNG data"
    assert storage.url(name) == "/media/logos/test.png"
    storage.delete(name)
    assert not storage.exists(name)


def test_media_view_serves_stored_file(client, db):
    from apps.core.views import media

    StoredFile.objects.create(name="strips/a.png", content=b"img", content_type="image/png", size=3)
    from django.test import RequestFactory

    response = media(RequestFactory().get("/media/strips/a.png"), "strips/a.png")
    assert response.status_code == 200
    assert response.content == b"img"
    assert response["Content-Type"] == "image/png"


def test_cron_requires_secret(client, db, settings):
    settings.CRON_SECRET = ""
    assert client.get(reverse("cron")).status_code == 404
    settings.CRON_SECRET = "s3cret"
    assert client.get(reverse("cron") + "?key=bad").status_code == 404
    response = client.get(reverse("cron") + "?key=s3cret")
    assert response.json() == {
        "ok": True,
        "expired_rewards": 0,
        "payment_reminders": {"soon": 0, "overdue": 0},
    }


def test_logo_upload_with_database_storage(owner_client, business):
    import io

    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (50, 50), "red").save(buf, "PNG")
    storages = {
        "default": {"BACKEND": "apps.core.storage.DatabaseStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    }
    with override_settings(STORAGES=storages):
        from django.core.files.uploadedfile import SimpleUploadedFile

        from apps.programs.images import logo_png

        business.logo = SimpleUploadedFile("logo.png", buf.getvalue(), content_type="image/png")
        business.save()
        assert StoredFile.objects.filter(name__startswith="logos/").exists()
        business.refresh_from_db()
        assert logo_png(business, 100, 100)


def test_transparent_logo_detection():
    import io

    from PIL import Image

    from apps.core.images import has_transparent_background

    cut = io.BytesIO()
    img = Image.new("RGBA", (100, 100), (0, 0, 0, 0))
    img.paste((200, 50, 50, 255), (25, 25, 75, 75))
    img.save(cut, "PNG")
    solid = io.BytesIO()
    Image.new("RGB", (100, 100), "white").save(solid, "PNG")
    assert has_transparent_background(cut) is True
    assert has_transparent_background(solid) is False
