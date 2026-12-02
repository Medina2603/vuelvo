import contextlib
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.core.codes import random_token
from apps.core.models import TimeStampedModel

CATEGORY_CHOICES = [
    ("cafe", "Cafetería"),
    ("bakery", "Panadería"),
    ("restaurant", "Restaurante"),
    ("fastfood", "Comida rápida"),
    ("icecream", "Heladería"),
    ("barber", "Barbería / peluquería"),
    ("beauty", "Uñas / belleza"),
    ("carwash", "Lavadero de carros"),
    ("gym", "Gimnasio / estudio"),
    ("store", "Tienda / minimercado"),
    ("other", "Otro"),
]

TIMEZONE_CHOICES = [
    ("America/Bogota", "Colombia (Bogotá)"),
    ("America/Mexico_City", "México (Ciudad de México)"),
    ("America/Lima", "Perú (Lima)"),
    ("America/Guayaquil", "Ecuador (Guayaquil)"),
    ("America/Caracas", "Venezuela (Caracas)"),
    ("America/Santiago", "Chile (Santiago)"),
    ("America/Argentina/Buenos_Aires", "Argentina (Buenos Aires)"),
    ("America/Panama", "Panamá"),
    ("America/New_York", "EE. UU. (Nueva York)"),
    ("Europe/Madrid", "España (Madrid)"),
]

DEFAULT_CONSENT_TEXT = (
    "Autorizo a {plataforma} a tratar mis datos (nombre, correo y celular) para crear y "
    "administrar mi tarjeta de lealtad de {negocio}, conforme a la Ley 1581 de 2012. "
    "{negocio} solo verá mi nombre, mis sellos y mis visitas; no tendrá mi correo ni mi celular."
)


MONTHLY = 1
ANNUAL = 12
BILLING_PERIODS = [(MONTHLY, "Mensual"), (ANNUAL, "Anual")]


class Business(TimeStampedModel):
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="owned_businesses"
    )
    name = models.CharField("nombre del negocio", max_length=80)
    slug = models.SlugField(unique=True, max_length=60)
    category = models.CharField("tipo de local", max_length=20, choices=CATEGORY_CHOICES)
    logo = models.ImageField("logo", upload_to="logos/", blank=True)
    logo_transparent = models.BooleanField(default=False)
    address = models.CharField("dirección", max_length=160, blank=True)
    city = models.CharField("ciudad", max_length=80, blank=True)
    phone = models.CharField("teléfono", max_length=30, blank=True)
    instagram = models.CharField("Instagram", max_length=60, blank=True)
    timezone = models.CharField(
        "zona horaria", max_length=40, choices=TIMEZONE_CHOICES, default="America/Bogota"
    )
    consent_text = models.TextField("texto de autorización de datos", blank=True)
    privacy_text = models.TextField("política de privacidad", blank=True)
    is_active = models.BooleanField(default=True)
    # Billing (managed by the platform owner in /plataforma/)
    # Price charged each billing period (a month, or a year for annual plans).
    monthly_price = models.PositiveIntegerField("valor del plan (COP)", default=0)
    billing_months = models.PositiveSmallIntegerField(
        "periodo de cobro", choices=BILLING_PERIODS, default=MONTHLY
    )
    paid_until = models.DateField("pagado hasta", null=True, blank=True)
    billing_notes = models.CharField("notas de cobro", max_length=200, blank=True)
    plan_started_on = models.DateField("cliente desde", null=True, blank=True)
    owner_whatsapp = models.CharField("WhatsApp del dueño", max_length=20, blank=True)
    # Scheduled price change (e.g. promo: 2 months at $40.000, then $59.900)
    price_after = models.PositiveIntegerField("precio después de la promo", null=True, blank=True)
    price_change_on = models.DateField("cambia de precio el", null=True, blank=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def consent_text_rendered(self):
        from django.conf import settings

        return DEFAULT_CONSENT_TEXT.replace("{negocio}", self.name).replace(
            "{plataforma}", settings.APP_NAME
        )

    def refresh_logo_flag(self):
        from apps.core.images import has_transparent_background

        if not self.logo:
            self.logo_transparent = False
            return
        try:
            self.logo.open("rb")
            self.logo_transparent = has_transparent_background(self.logo)
        except Exception:
            self.logo_transparent = False
        finally:
            with contextlib.suppress(Exception):
                self.logo.close()

    @property
    def instagram_handle(self):
        return self.instagram.lstrip("@").strip()

    @property
    def owner_whatsapp_digits(self) -> str:
        """Owner WhatsApp in international format (falls back to the business phone)."""
        digits = "".join(ch for ch in (self.owner_whatsapp or self.phone) if ch.isdigit())
        if len(digits) == 10 and digits.startswith("3"):
            digits = "57" + digits
        return digits if len(digits) >= 10 else ""

    @property
    def is_annual(self) -> bool:
        return self.billing_months == ANNUAL

    @property
    def period_name(self) -> str:
        """'anualidad' or 'mensualidad' (Spanish UI copy)."""
        return "anualidad" if self.is_annual else "mensualidad"

    @property
    def period_suffix(self) -> str:
        return "/año" if self.is_annual else "/mes"

    @property
    def monthly_equivalent(self) -> int:
        return self.monthly_price // (self.billing_months or 1)

    @property
    def billing_status(self) -> str:
        """'al_dia', 'por_vencer' (≤5 days), 'vencido' or 'sin_pago'."""
        from datetime import timedelta

        if not self.paid_until:
            return "sin_pago"
        today = timezone.localdate()
        if self.paid_until < today:
            return "vencido"
        if self.paid_until - today <= timedelta(days=5):
            return "por_vencer"
        return "al_dia"


PAYMENT_METHODS = [
    ("nequi", "Nequi"),
    ("daviplata", "Daviplata"),
    ("bancolombia", "Bancolombia"),
    ("transferencia", "Otra transferencia"),
    ("efectivo", "Efectivo"),
    ("wompi", "Wompi"),
    ("otro", "Otro"),
]


class Payment(TimeStampedModel):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="payments")
    amount = models.PositiveIntegerField("valor (COP)")
    paid_on = models.DateField("fecha de pago", default=timezone.localdate)
    method = models.CharField("medio de pago", max_length=20, choices=PAYMENT_METHODS, blank=True)
    period_end = models.DateField("cubre hasta")
    note = models.CharField("nota", max_length=200, blank=True)
    # Payment-gateway transaction id (Wompi). Unique so webhook retries never double-count.
    external_id = models.CharField(max_length=64, unique=True, null=True, blank=True)
    registered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    # Voided payments stay for the record but never count as money received.
    voided_at = models.DateTimeField("anulado el", null=True, blank=True)
    voided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    void_reason = models.CharField("motivo de anulación", max_length=200, blank=True)

    class Meta:
        ordering = ["-paid_on", "-created_at"]

    @property
    def is_voided(self) -> bool:
        return self.voided_at is not None


class PaymentReminder(TimeStampedModel):
    """One row per reminder email sent, so each one goes out once per billing period."""

    SOON = "soon"
    OVERDUE = "overdue"
    KIND_CHOICES = [(SOON, "Vence pronto"), (OVERDUE, "Vencido")]

    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="reminders")
    kind = models.CharField(max_length=10, choices=KIND_CHOICES)
    period_end = models.DateField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["business", "kind", "period_end"], name="one_reminder_per_period"
            )
        ]


class Membership(TimeStampedModel):
    OWNER = "owner"
    STAFF = "staff"
    ROLE_CHOICES = [(OWNER, "Dueño"), (STAFF, "Personal")]

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships"
    )
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default=STAFF)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "business"], name="unique_membership")
        ]

    def __str__(self):
        return f"{self.user} @ {self.business} ({self.role})"

    @property
    def is_owner(self):
        return self.role == self.OWNER


def _invite_expiry():
    return timezone.now() + timedelta(days=7)


class StaffInvite(TimeStampedModel):
    business = models.ForeignKey(Business, on_delete=models.CASCADE, related_name="invites")
    email = models.EmailField("correo")
    token = models.CharField(max_length=64, unique=True, default=random_token)
    role = models.CharField(max_length=10, choices=Membership.ROLE_CHOICES, default="staff")
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    expires_at = models.DateTimeField(default=_invite_expiry)
    accepted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    @property
    def is_valid(self):
        return self.accepted_at is None and self.expires_at > timezone.now()
