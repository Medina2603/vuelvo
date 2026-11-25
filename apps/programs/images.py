"""Pillow image generation: the stamp grid strip used by Apple, Google and the web card."""

import contextlib
import hashlib
import io
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from PIL import Image, ImageDraw

from apps.core.colors import hex_to_rgb, mix

STAMPS_DIR = Path(settings.BASE_DIR) / "static" / "stamps" / "png"
BASE_W, BASE_H = 375, 123  # Apple storeCard strip @1x


@lru_cache(maxsize=64)
def _icon_mask(name: str, size: int) -> Image.Image:
    path = STAMPS_DIR / f"{name}.png"
    if not path.exists():
        path = STAMPS_DIR / "star.png"
    icon = Image.open(path).convert("RGBA")
    return icon.getchannel("A").resize((size, size), Image.LANCZOS)


def _layout(n: int) -> tuple[int, int]:
    """Return (rows, cols) for n stamps."""
    if n <= 6:
        return 1, n
    rows = 2
    cols = -(-n // rows)
    return rows, cols


def strip_key(*, required, filled, icon, background, foreground, scale=1, pattern="none") -> str:
    raw = f"v3|{required}|{filled}|{icon}|{background}|{foreground}|{scale}|{pattern}"
    return hashlib.sha1(raw.encode()).hexdigest()[:20]


@lru_cache(maxsize=512)
def render_strip(
    *,
    required: int,
    filled: int,
    icon: str,
    background: str,
    foreground: str,
    scale: int = 1,
    pattern: str = "none",
) -> bytes:
    """Render the stamp grid as PNG bytes over the card pattern. The last slot shows a gift."""
    from .patterns import draw_raw

    filled = max(0, min(filled, required))
    w, h = BASE_W * scale, BASE_H * scale
    bg = hex_to_rgb(background)
    fg = hex_to_rgb(foreground)
    panel_hex = mix(background, foreground, 0.08)
    panel = hex_to_rgb(panel_hex)
    outline = hex_to_rgb(mix(panel_hex, foreground, 0.4))
    img = Image.new("RGBA", (w, h), (*bg, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, w, h], fill=(*panel, 255))
    draw_raw(img, pattern, foreground, icon, unit=scale)
    draw = ImageDraw.Draw(img)

    rows, cols = _layout(required)
    pad_x, pad_y = 18 * scale, 12 * scale
    gap = 8 * scale
    cell = min((w - 2 * pad_x - (cols - 1) * gap) / cols, (h - 2 * pad_y - (rows - 1) * gap) / rows)
    cell = int(cell)
    grid_w = cols * cell + (cols - 1) * gap
    grid_h = rows * cell + (rows - 1) * gap
    ox = (w - grid_w) // 2
    oy = (h - grid_h) // 2
    ring = max(2, int(cell * 0.06))
    icon_size = int(cell * 0.56)

    for i in range(required):
        r, c = divmod(i, cols)
        x = ox + c * (cell + gap)
        y = oy + r * (cell + gap)
        box = [x, y, x + cell, y + cell]
        is_last = i == required - 1
        name = "gift" if is_last else icon
        mask = _icon_mask(name, icon_size)
        ix = x + (cell - icon_size) // 2
        iy = y + (cell - icon_size) // 2
        if i < filled:
            draw.ellipse(box, fill=(*fg, 255))
            img.paste(Image.new("RGBA", mask.size, (*bg, 255)), (ix, iy), mask)
        else:
            draw.ellipse(box, fill=(*panel, 255), outline=(*outline, 255), width=ring)
            faint = mask.point(lambda a: int(a * 0.35))
            img.paste(Image.new("RGBA", mask.size, (*fg, 255)), (ix, iy), faint)
    out = io.BytesIO()
    img.convert("RGB").save(out, "PNG", optimize=True)
    return out.getvalue()


def strip_for_member(member, scale=1) -> bytes:
    p = member.program
    return render_strip(
        required=p.stamps_required,
        filled=member.stamps_in_card,
        icon=p.stamp_icon,
        background=p.background_color,
        foreground=p.foreground_color,
        scale=scale,
        pattern=p.pattern,
    )


def public_strip_url(program, filled: int) -> str:
    """Save the strip (3x) to public storage once and return its absolute URL (Google heroImage)."""
    from django.core.files.base import ContentFile
    from django.core.files.storage import default_storage

    params = {
        "required": program.stamps_required,
        "filled": min(filled, program.stamps_required),
        "icon": program.stamp_icon,
        "background": program.background_color,
        "foreground": program.foreground_color,
        "scale": 3,
        "pattern": program.pattern,
    }
    name = f"strips/{strip_key(**params)}.png"
    if not default_storage.exists(name):
        default_storage.save(name, ContentFile(render_strip(**params)))
    url = default_storage.url(name)
    return url if url.startswith("http") else settings.SITE_URL + url


def square_icon(program, size: int) -> bytes:
    """App icon for the pass: stamp icon over the program color."""
    bg = hex_to_rgb(program.background_color)
    fg = hex_to_rgb(program.foreground_color)
    img = Image.new("RGBA", (size, size), (*bg, 255))
    mask = _icon_mask(program.stamp_icon, int(size * 0.66))
    off = (size - mask.size[0]) // 2
    img.paste(Image.new("RGBA", mask.size, (*fg, 255)), (off, off), mask)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()


def logo_png(business, max_w: int, max_h: int) -> bytes | None:
    """Business logo fitted in a box, transparent background. None if no logo."""
    if not business.logo:
        return None
    try:
        business.logo.open("rb")
        img = Image.open(business.logo).convert("RGBA")
    except Exception:
        return None
    finally:
        with contextlib.suppress(Exception):
            business.logo.close()
    img.thumbnail((max_w, max_h), Image.LANCZOS)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()
