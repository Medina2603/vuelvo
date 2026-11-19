"""Store uploaded files (logos, stamp strips) inside PostgreSQL.

Free hosts (Render, etc.) have no persistent disk and an S3/R2 bucket adds another account.
Files here are small (logos ≤ 2 MB, strips ~10 KB), so the database is a fine place for them.
They are served by apps.core.views.media.
"""

import mimetypes

from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible


@deconstructible
class DatabaseStorage(Storage):
    def _model(self):
        from .models import StoredFile

        return StoredFile

    def _open(self, name, mode="rb"):
        obj = self._model().objects.get(name=name)
        return ContentFile(bytes(obj.content), name=name)

    def _save(self, name, content):
        content.seek(0) if hasattr(content, "seek") else None
        data = content.read()
        ctype = mimetypes.guess_type(name)[0] or "application/octet-stream"
        self._model().objects.update_or_create(
            name=name, defaults={"content": data, "content_type": ctype, "size": len(data)}
        )
        return name

    def exists(self, name):
        return self._model().objects.filter(name=name).exists()

    def delete(self, name):
        self._model().objects.filter(name=name).delete()

    def size(self, name):
        return self._model().objects.values_list("size", flat=True).get(name=name)

    def url(self, name):
        from django.conf import settings

        return f"{settings.MEDIA_URL}{name}"

    def get_available_name(self, name, max_length=None):
        if not self.exists(name):
            return name
        return super().get_available_name(name, max_length)
