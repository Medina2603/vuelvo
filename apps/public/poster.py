"""Printable poster (WeasyPrint) and social-media PNG for a business's club."""

import base64
import io
import textwrap
from pathlib import Path

from django.conf import settings
from django.template.loader import render_to_string
from django.urls import reverse
from PIL import Image, ImageDraw, ImageFont

from apps.core.colors import hex_to_rgb, mix
from apps.members.qr import qr_png, qr_svg
from apps.programs.images import logo_png

SIZES = {
    "carta": {"page": "letter", "height": "11in", "label": "Carta"},
    "media": {"page": "5.5in 8.5in", "height": "8.5in", "label": "Media carta"},
    "tent": {"page": "letter landscape", "height": "4.25in", "label": "Tent card (doblable)"},
}
FONTS_DIR = Path(settings.BASE_DIR) / "static" / "fonts"


def join_url(business) -> str:
    return settings.SITE_URL + reverse("members:join", args=[business.slug])


def _data_uri(png: bytes | None) -> str:
    return f"data:image/png;base64,{base64.b64encode(png).decode()}" if png else ""


def _stamp_svg(name: str, color: str) -> str:
    from apps.programs.views import stamp_svgs

    return stamp_svgs().get(name, "").replace("currentColor", color)


def poster_context(business) -> dict:
    program = business.program
    return {
        "business": business,
        "program": program,
        "join_url": join_url(business),
        "qr_svg": qr_svg(join_url(business), border=0),
        "logo": _data_uri(logo_png(business, 600, 600)),
        "app_name": settings.APP_NAME,
        "soft_bg": mix(program.background_color, "#FFFFFF", 0.88),
        "stamp_svg": _stamp_svg(program.stamp_icon, program.background_color),
        "gift_svg": _stamp_svg("gift", "#3B2A05"),
        "stamps": list(range(program.stamps_required)),
        "fonts_dir": FONTS_DIR.as_uri(),
    }


def poster_pdf(business, size: str = "carta") -> bytes:
    from weasyprint import HTML

    if size not in SIZES:
        size = "carta"
    ctx = poster_context(business) | {
        "size": size,
        "page": SIZES[size]["page"],
        "panel_height": SIZES[size]["height"],
    }
    html = render_to_string("public/poster.html", ctx)
    return HTML(string=html, base_url=settings.SITE_URL).write_pdf()


def _font(size: int, weight: str = "Regular"):
    """Bundled Lato (OFL) so accents render the same on every server."""
    return ImageFont.truetype(str(FONTS_DIR / f"Lato-{weight}.ttf"), size)


def social_png(business) -> bytes:
    """1080×1080 square for Instagram / WhatsApp status."""
    program = business.program
    bg = hex_to_rgb(program.background_color)
    fg = hex_to_rgb(program.foreground_color)
    label = hex_to_rgb(program.label_color)
    size = 1080
    img = Image.new("RGB", (size, size), bg)
    draw = ImageDraw.Draw(img)
    draw.ellipse(
        [700, -220, 1300, 380],
        fill=hex_to_rgb(mix(program.background_color, program.foreground_color, 0.1)),
    )

    y = 90
    logo = logo_png(business, 180, 180)
    if logo:
        li = Image.open(io.BytesIO(logo)).convert("RGBA")
        img.paste(li, ((size - li.width) // 2, y), li)
        y += li.height + 30
    draw.text(
        (size // 2, y), business.name.upper(), font=_font(34, "Bold"), fill=label, anchor="ma"
    )
    y += 64
    for line in textwrap.wrap(f"Únete al club de {business.name}", width=22)[:2]:
        draw.text((size // 2, y), line, font=_font(76, "Black"), fill=fg, anchor="ma")
        y += 84
    y += 10
    for line in textwrap.wrap(
        f"Junta {program.stamps_required} sellos y gana: {program.reward_title}", width=36
    )[:2]:
        draw.text((size // 2, y), line, font=_font(40), fill=fg, anchor="ma")
        y += 52
    qr_size = min(400, size - y - 140)
    qr = Image.open(io.BytesIO(qr_png(join_url(business), size=qr_size, border=2)))
    card = Image.new("RGB", (qr_size + 40, qr_size + 40), (255, 255, 255))
    card.paste(qr, (20, 20))
    img.paste(card, ((size - card.width) // 2, y + 20))
    draw.text(
        (size // 2, size - 70),
        "Escanéalo con la cámara de tu celular",
        font=_font(32, "Bold"),
        fill=label,
        anchor="ma",
    )
    out = io.BytesIO()
    img.save(out, "PNG", optimize=True)
    return out.getvalue()
