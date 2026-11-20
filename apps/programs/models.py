from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.core.colors import auto_foreground, mix
from apps.core.models import TimeStampedModel

from .categories import STAMP_ICONS


class LoyaltyProgram(TimeStampedModel):
    STRIP_CHOICES = [("grid", "Cuadrícula"), ("row", "Fila")]
    PATTERN_CHOICES = [
        ("dots", "Pepitas"),
        ("none", "Liso"),
        ("grid", "Cuadrícula"),
        ("stripes", "Rayas"),
        ("waves", "Ondas"),
        ("icons", "Íconos del sello"),
    ]

    business = models.OneToOneField(
        "businesses.Business", on_delete=models.CASCADE, related_name="program"
    )
    name = models.CharField("nombre del club", max_length=60)
    stamps_required = models.PositiveSmallIntegerField(
        "meta de sellos", default=8, validators=[MinValueValidator(3), MaxValueValidator(20)]
    )
    reward_title = models.CharField("recompensa", max_length=40)
    reward_description = models.CharField("detalle de la recompensa", max_length=200, blank=True)
    welcome_stamps = models.PositiveSmallIntegerField(
        "sellos de bienvenida", default=0, validators=[MaxValueValidator(2)]
    )
    allow_multiple_stamps = models.BooleanField("permitir varios sellos por visita", default=False)
    max_stamps_per_visit = models.PositiveSmallIntegerField(
        "máximo de sellos por visita",
        default=3,
        validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    stamp_cooldown_minutes = models.PositiveIntegerField(
        "minutos mínimos entre sellos", default=60, validators=[MaxValueValidator(60 * 24 * 7)]
    )
    reward_expiration_days = models.PositiveIntegerField(
        "días para usar el premio",
        null=True,
        blank=True,
        validators=[MinValueValidator(1), MaxValueValidator(365)],
    )
    terms = models.TextField("términos y condiciones", blank=True)

    background_color = models.CharField("color de fondo", max_length=7, default="#E2572B")
    foreground_color = models.CharField("color del texto", max_length=7, default="#FFFFFF")
    label_color = models.CharField("color de etiquetas", max_length=7, default="#FFE3D6")
    stamp_icon = models.CharField("ícono del sello", max_length=20, choices=STAMP_ICONS)
    strip_style = models.CharField(max_length=10, choices=STRIP_CHOICES, default="grid")
    pattern = models.CharField(
        "fondo de la tarjeta", max_length=10, choices=PATTERN_CHOICES, default="dots"
    )

    design_version = models.PositiveIntegerField(default=1)
    google_class_id = models.CharField(max_length=200, blank=True)
    is_active = models.BooleanField(default=True)

    def __str__(self):
        return self.name

    def apply_auto_colors(self):
        self.foreground_color = auto_foreground(self.background_color)
        self.label_color = mix(self.foreground_color, self.background_color, 0.25)

    @property
    def bg_dark(self):
        return mix(self.background_color, "#000000", 0.28)

    @property
    def bg_light(self):
        return mix(self.background_color, "#FFFFFF", 0.18)

    @property
    def bg_soft(self):
        return mix(self.background_color, "#FFFFFF", 0.88)

    @property
    def goal_phrase(self):
        return f"Junta {self.stamps_required} sellos y gana: {self.reward_title}"
