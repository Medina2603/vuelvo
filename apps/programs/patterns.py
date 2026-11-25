"""Background patterns for the card, signup page, posters and images (one source of truth)."""

from urllib.parse import quote

from apps.core.colors import hex_to_rgb

PATTERNS = ["dots", "none", "grid", "stripes", "waves", "icons"]


def _icon_tile(program, size: int = 56) -> str:
    from apps.programs.views import stamp_svgs

    svg = stamp_svgs().get(program.stamp_icon, "")
    inner = svg.split(">", 1)[1].rsplit("</svg>", 1)[0] if svg else ""
    color = program.foreground_color
    tile = (
        "<svg xmlns='http://www.w3.org/2000/svg' "
        f"width='{size}' height='{size}' viewBox='0 0 48 48'>"
        f"<g transform='translate(4 4) rotate(-12 10 10) scale(0.8)' fill='none' stroke='{color}' "
        f"stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>{inner}</g>"
        f"<g transform='translate(28 28) rotate(14 10 10) scale(0.6)' fill='none' stroke='{color}' "
        f"stroke-width='2.4' stroke-linecap='round' stroke-linejoin='round'>{inner}</g></svg>"
    )
    return "data:image/svg+xml," + quote(tile)


def css(program, scale: float = 1.0) -> str:
    """CSS declarations (background-image + size) for an overlay div. Empty for 'none'."""
    fg = program.foreground_color
    s = scale
    p = program.pattern
    if p == "none":
        return ""
    if p == "grid":
        return (
            f"background-image: linear-gradient({fg} 1px, transparent 1px), "
            f"linear-gradient(90deg, {fg} 1px, transparent 1px); "
            f"background-size: {18 * s:.0f}px {18 * s:.0f}px;"
        )
    if p == "stripes":
        return (
            f"background-image: repeating-linear-gradient(45deg, {fg} 0 {2 * s:.0f}px, "
            f"transparent {2 * s:.0f}px {13 * s:.0f}px);"
        )
    if p == "waves":
        return (
            f"background-image: repeating-radial-gradient(circle at 0 0, transparent 0 "
            f"{12 * s:.0f}px, {fg} {12 * s:.0f}px {13.5 * s:.1f}px); "
            f"background-size: {44 * s:.0f}px {44 * s:.0f}px;"
        )
    if p == "icons":
        return f'background-image: url("{_icon_tile(program)}"); background-size: {56 * s:.0f}px;'
    return (
        f"background-image: radial-gradient({fg} {1.3 * s:.1f}px, transparent {1.4 * s:.1f}px); "
        f"background-size: {15 * s:.0f}px {15 * s:.0f}px;"
    )


def opacity(program) -> float:
    return {"icons": 0.16, "grid": 0.10, "stripes": 0.10, "waves": 0.12}.get(program.pattern, 0.13)


# Same opacity as the CSS overlay (`opacity()`), as 0-255 alpha for Pillow.
ALPHA = {"icons": 41, "grid": 26, "stripes": 26, "waves": 31}
DEFAULT_ALPHA = 33


def draw(img, program, alpha: int = 34):
    """Draw the pattern on a Pillow RGBA image (social image, QR sticker)."""
    return draw_raw(img, program.pattern, program.foreground_color, program.stamp_icon, alpha)


def draw_raw(img, pattern, foreground, icon, alpha=None, unit=None):
    """Draw a pattern from plain values (cacheable). `unit`: px per CSS px, like the web card."""
    from PIL import Image, ImageDraw

    p = pattern
    if p == "none" or p not in PATTERNS:
        return img
    if alpha is None:
        alpha = ALPHA.get(p, DEFAULT_ALPHA)
    w, h = img.size
    fg = hex_to_rgb(foreground)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    col = (*fg, alpha)
    u = unit
    lw = max(1, round(u)) if u else 2
    if p == "grid":
        step = round(18 * u) if u else max(24, w // 40)
        for x in range(0, w, step):
            d.line([(x, 0), (x, h)], fill=col, width=lw)
        for y in range(0, h, step):
            d.line([(0, y), (w, y)], fill=col, width=lw)
    elif p == "stripes":
        step = round(13 * u) if u else max(22, w // 45)
        width = max(1, round(2 * u)) if u else 3
        for x in range(-h, w, step):
            d.line([(x, h), (x + h, 0)], fill=col, width=width)
    elif p == "waves":
        step = round(44 * u) if u else max(60, w // 16)
        ring = round(13 * u) if u else 18
        for cx in range(0, w + step, step):
            for cy in range(0, h + step, step):
                for r in range(ring, step, ring):
                    d.arc([cx - r, cy - r, cx + r, cy + r], 0, 90, fill=col, width=lw)
    elif p == "icons":
        from apps.programs.images import _icon_mask

        step = round(56 * u) if u else max(80, w // 12)
        mask = _icon_mask(icon, int(step * 0.45))
        tint = Image.new("RGBA", mask.size, (*fg, min(255, alpha + 20)))
        for row, y in enumerate(range(0, h, step)):
            for x in range(0 if row % 2 else step // 2, w, step):
                layer.paste(tint, (x, y), mask)
    else:  # dots
        step = round(15 * u) if u else max(18, w // 60)
        dot = max(2, round(2.6 * u)) if u else 3
        for y in range(0, h, step):
            for x in range(0, w, step):
                d.ellipse([x, y, x + dot, y + dot], fill=col)
    img.alpha_composite(layer)
    return img
