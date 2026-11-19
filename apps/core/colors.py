"""Color helpers shared by the editor, pass builders and image generators."""

import re

HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def rgb_css(value: str) -> str:
    r, g, b = hex_to_rgb(value)
    return f"rgb({r}, {g}, {b})"


def relative_luminance(value: str) -> float:
    def channel(c: int) -> float:
        c = c / 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = hex_to_rgb(value)
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast_ratio(a: str, b: str) -> float:
    la, lb = relative_luminance(a), relative_luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def auto_foreground(background: str) -> str:
    """Pick white or near-black text, whichever contrasts more with the background."""
    light, dark = "#FFFFFF", "#1F1A17"
    return light if contrast_ratio(background, light) >= contrast_ratio(background, dark) else dark


def mix(a: str, b: str, amount: float) -> str:
    """Blend color a towards b by `amount` (0..1)."""
    ra, ga, ba = hex_to_rgb(a)
    rb, gb, bb = hex_to_rgb(b)
    r = round(ra + (rb - ra) * amount)
    g = round(ga + (gb - ga) * amount)
    bl = round(ba + (bb - ba) * amount)
    return f"#{r:02X}{g:02X}{bl:02X}"
