import io
import uuid

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

MAX_LOGO_SIDE = 800


def optimize_logo(uploaded) -> ContentFile:
    """Shrink an uploaded logo to ≤800 px PNG so it stays small (it may live in the database)."""
    uploaded.seek(0)
    img = ImageOps.exif_transpose(Image.open(uploaded)).convert("RGBA")
    img.thumbnail((MAX_LOGO_SIDE, MAX_LOGO_SIDE), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    return ContentFile(out.getvalue(), name=f"{uuid.uuid4().hex[:12]}.png")
