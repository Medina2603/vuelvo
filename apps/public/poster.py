"""Printable poster (WeasyPrint) and social-media PNG for a business's club."""

import base64
import io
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


def _pattern_css(program) -> str:
    from apps.programs.patterns import css

    return css(program, 1.5)


def _pattern_opacity(program) -> str:
    from apps.programs.patterns import opacity

    return f"{opacity(program):.2f}"


def _stamp_svg(name: str, color: str) -> str:
    from apps.programs.views import stamp_svgs

    return stamp_svgs().get(name, "").replace("currentColor", color)


def poster_context(business) -> dict:
    program = business.program
    return {
        "WALLETS_VISIBLE": settings.WALLETS_VISIBLE,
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
        "pattern_css": _pattern_css(program),
        "pattern_opacity": _pattern_opacity(program),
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


GOLD = (212, 175, 55)
GOLD_LIGHT = (240, 210, 122)
INK = (59, 42, 5)


def _gradient(size, top, mid, bottom):
    """Vertical 3-stop gradient (built as a 1px column, then stretched: fast on small CPUs)."""
    w, h = size
    col = Image.new("RGB", (1, h))
    px = col.load()
    for y in range(h):
        t = y / max(1, h - 1)
        a, b, u = (top, mid, t * 2) if t < 0.5 else (mid, bottom, (t - 0.5) * 2)
        px[0, y] = tuple(round(a[i] + (b[i] - a[i]) * u) for i in range(3))
    return col.resize((w, h))


def _decorate(img, program):
    """Dot texture + soft glows, like the web card."""
    from PIL import ImageFilter

    w, h = img.size
    fg = hex_to_rgb(program.foreground_color)
    glow = Image.new("RGBA", img.size, (0, 0, 0, 0))
    g = ImageDraw.Draw(glow)
    g.ellipse([int(w * 0.62), -int(h * 0.25), int(w * 1.25), int(h * 0.38)], fill=(*fg, 40))
    g.ellipse([-int(w * 0.3), int(h * 0.7), int(w * 0.35), int(h * 1.25)], fill=(*GOLD, 70))
    glow = glow.filter(ImageFilter.GaussianBlur(w // 18))
    from apps.programs.patterns import draw as draw_pattern

    base = img.convert("RGBA")
    base.alpha_composite(glow)
    return draw_pattern(base, program)


def _pill(draw, center_x, y, text, font, fill, text_fill, pad_x=34, pad_y=16):
    tw = draw.textlength(text, font=font)
    h = font.size + pad_y * 2
    box = [center_x - tw / 2 - pad_x, y, center_x + tw / 2 + pad_x, y + h]
    draw.rounded_rectangle(box, radius=h / 2, fill=fill)
    draw.text((center_x, y + h / 2), text, font=font, fill=text_fill, anchor="mm")
    return h


def _stamp_row(img, program, center_x, y, size):
    from apps.programs.images import _icon_mask

    n = program.stamps_required
    gap = size // 5
    total = n * size + (n - 1) * gap
    if total > img.width - 120:
        size = int((img.width - 120 - (n - 1) * gap) / n)
        total = n * size + (n - 1) * gap
    x = center_x - total // 2
    d = ImageDraw.Draw(img)
    fg = hex_to_rgb(program.foreground_color)
    bg = hex_to_rgb(program.background_color)
    label = hex_to_rgb(program.label_color)
    for i in range(n):
        box = [x, y, x + size, y + size]
        last = i == n - 1
        if last:
            d.ellipse(box, fill=GOLD)
            mask = _icon_mask("gift", int(size * 0.58))
            color = INK
        elif i < 2:
            d.ellipse(box, fill=fg)
            mask = _icon_mask(program.stamp_icon, int(size * 0.58))
            color = bg
        else:
            d.ellipse(box, outline=label, width=max(3, size // 16))
            mask = None
        if mask is not None:
            off = (size - mask.size[0]) // 2
            img.paste(Image.new("RGBA", mask.size, (*color, 255)), (x + off, y + off), mask)
        x += size + gap
    return size


def _qr_card(img, url, center_x, y, qr_size, tag_bg):
    d = ImageDraw.Draw(img)
    pad = qr_size // 12
    card_w = qr_size + pad * 2
    x0 = center_x - card_w // 2
    border = max(6, qr_size // 50)
    d.rounded_rectangle(
        [x0 - border, y - border, x0 + card_w + border, y + card_w + border],
        radius=qr_size // 7,
        fill=GOLD_LIGHT,
    )
    d.rounded_rectangle([x0, y, x0 + card_w, y + card_w], radius=qr_size // 8, fill=(255, 255, 255))
    qr = Image.open(io.BytesIO(qr_png(url, size=qr_size, border=1)))
    img.paste(qr, (x0 + pad, y + pad))
    tag_font = _font(max(22, qr_size // 14), "Black")
    _pill(
        d,
        center_x,
        y - border - tag_font.size,
        "ESCANÉAME",
        tag_font,
        tag_bg,
        (255, 255, 255),
        pad_x=28,
        pad_y=10,
    )
    return card_w + border * 2


def _paste_logo(img, business, cx, y, box):
    """Cut-out logos are pasted as-is; logos with a background become a round badge."""
    from PIL import ImageOps

    data = logo_png(business, box, box)
    if not data:
        return 0
    li = Image.open(io.BytesIO(data)).convert("RGBA")
    if business.logo_transparent:
        img.paste(li, (cx - li.width // 2, y), li)
        return li.height
    li = ImageOps.fit(li, (box, box))
    mask = Image.new("L", (box, box), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, box, box], fill=255)
    ring = box + 16
    ImageDraw.Draw(img).ellipse(
        [cx - ring // 2, y - 8, cx + ring // 2, y - 8 + ring], fill=(255, 255, 255)
    )
    img.paste(li, (cx - box // 2, y), mask)
    return box


def social_png(business) -> bytes:
    """1080×1080 square for Instagram / WhatsApp status, matching the poster design."""
    program = business.program
    fg = hex_to_rgb(program.foreground_color)
    label = hex_to_rgb(program.label_color)
    size = 1080
    img = _decorate(
        _gradient(
            (size, size),
            hex_to_rgb(program.bg_light),
            hex_to_rgb(program.background_color),
            hex_to_rgb(program.bg_dark),
        ),
        program,
    )
    d = ImageDraw.Draw(img)
    cx, y = size // 2, 56
    logo_h = _paste_logo(img, business, cx, y, 150)
    if logo_h:
        y += logo_h + 26
    d.text(
        (cx, y), "  ".join(business.name.upper()), font=_font(24, "Bold"), fill=label, anchor="ma"
    )
    y += 50
    head, word = "Únete a nuestro ", "club"
    f = _font(74, "Black")
    w_head, w_word = d.textlength(head, font=f), d.textlength(word, font=f)
    x0 = cx - (w_head + w_word) / 2
    d.text((x0, y), head, font=f, fill=fg)
    d.text((x0 + w_head, y), word, font=f, fill=GOLD_LIGHT)
    y += 96
    d.text(
        (cx, y),
        f"Junta {program.stamps_required} sellos y gana",
        font=_font(36, "Bold"),
        fill=fg,
        anchor="ma",
    )
    y += 56
    y += (
        _pill(
            d,
            cx,
            y,
            f"🎁 {program.reward_title}"[:40].replace("🎁 ", ""),
            _font(36, "Black"),
            GOLD,
            INK,
        )
        + 26
    )
    _stamp_row(img, program, cx, y, 54)
    y += 54 + 60
    qr_size = max(300, min(360, size - y - 140))
    _qr_card(img, join_url(business), cx, y, qr_size, hex_to_rgb(program.bg_dark))
    d.text(
        (cx, size - 62),
        "Escanéalo con la cámara de tu celular",
        font=_font(30, "Bold"),
        fill=fg,
        anchor="ma",
    )
    out = io.BytesIO()
    img.convert("RGB").save(out, "PNG", optimize=True)
    return out.getvalue()


def qr_sticker_png(business) -> bytes:
    """Printable QR sticker (1200×1500): QR in a branded frame with a call to action."""
    program = business.program
    w, h = 1200, 1500
    fg = hex_to_rgb(program.foreground_color)
    img = _decorate(
        _gradient(
            (w, h),
            hex_to_rgb(program.bg_light),
            hex_to_rgb(program.background_color),
            hex_to_rgb(program.bg_dark),
        ),
        program,
    )
    d = ImageDraw.Draw(img)
    cx = w // 2
    d.text(
        (cx, 70),
        "  ".join(business.name.upper()),
        font=_font(36, "Bold"),
        fill=hex_to_rgb(program.label_color),
        anchor="ma",
    )
    d.text((cx, 130), "Únete al club", font=_font(92, "Black"), fill=fg, anchor="ma")
    _stamp_row(img, program, cx, 265, 70)
    _qr_card(img, join_url(business), cx, 440, 760, hex_to_rgb(program.bg_dark))
    _pill(
        d,
        cx,
        h - 150,
        f"Junta {program.stamps_required} sellos y gana: {program.reward_title}"[:52],
        _font(38, "Black"),
        GOLD,
        INK,
    )
    out = io.BytesIO()
    img.convert("RGB").save(out, "PNG", optimize=True)
    return out.getvalue()
