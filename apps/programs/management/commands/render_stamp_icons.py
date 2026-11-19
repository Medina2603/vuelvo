"""Pre-render static/stamps/*.svg into black-on-transparent PNG masks.

The PNGs are committed so the runtime only needs Pillow (no cairo in production).
Re-run this command after editing an SVG icon.
"""

from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

SIZE = 256


class Command(BaseCommand):
    help = "Renderiza los íconos SVG de sellos a PNG (máscaras) en static/stamps/png/."

    def handle(self, *args, **options):
        import cairosvg

        src = Path(settings.BASE_DIR) / "static" / "stamps"
        out = src / "png"
        out.mkdir(exist_ok=True)
        for svg in sorted(src.glob("*.svg")):
            data = svg.read_text().replace("currentColor", "#000000")
            cairosvg.svg2png(
                bytestring=data.encode(),
                write_to=str(out / f"{svg.stem}.png"),
                output_width=SIZE,
                output_height=SIZE,
            )
            self.stdout.write(f"  {svg.stem}.png")
        self.stdout.write(self.style.SUCCESS("Íconos renderizados."))
