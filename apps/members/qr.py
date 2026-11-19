import io

import qrcode
import qrcode.image.svg
from qrcode.constants import ERROR_CORRECT_M


def qr_svg(data: str, *, border: int = 1) -> str:
    qr = qrcode.QRCode(error_correction=ERROR_CORRECT_M, border=border, box_size=10)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(image_factory=qrcode.image.svg.SvgPathImage)
    out = io.BytesIO()
    img.save(out)
    return out.getvalue().decode()


def qr_png(
    data: str, *, size: int = 1024, fill="#000000", back="#FFFFFF", border: int = 2
) -> bytes:
    qr = qrcode.QRCode(error_correction=ERROR_CORRECT_M, border=border, box_size=20)
    qr.add_data(data)
    qr.make(fit=True)
    img = qr.make_image(fill_color=fill, back_color=back).convert("RGB")
    from PIL import Image

    img = img.resize((size, size), Image.NEAREST)
    out = io.BytesIO()
    img.save(out, "PNG")
    return out.getvalue()
