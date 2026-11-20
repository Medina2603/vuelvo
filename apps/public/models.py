from django.db import models

from apps.businesses.models import CATEGORY_CHOICES
from apps.core.models import TimeStampedModel


class Lead(TimeStampedModel):
    """A business that asked for a demo from the landing page."""

    PREFERENCE_CHOICES = [
        ("visita", "Que me visiten en el local"),
        ("reunion", "Reunión virtual"),
        ("llamada", "Llamada o WhatsApp"),
    ]
    STATUS_CHOICES = [
        ("nuevo", "Nuevo"),
        ("contactado", "Contactado"),
        ("agendado", "Agendado"),
        ("cliente", "Cliente"),
        ("descartado", "Descartado"),
    ]

    name = models.CharField("tu nombre", max_length=80)
    business_name = models.CharField("nombre del negocio", max_length=80)
    category = models.CharField("tipo de local", max_length=20, choices=CATEGORY_CHOICES)
    city = models.CharField("ciudad", max_length=80)
    phone = models.CharField("WhatsApp", max_length=30)
    email = models.EmailField("correo", blank=True)
    preference = models.CharField(
        "¿cómo prefieres la demo?", max_length=10, choices=PREFERENCE_CHOICES, default="visita"
    )
    message = models.TextField("¿algo más?", blank=True)
    plan = models.CharField("plan de interés", max_length=20, blank=True)
    referred_from = models.CharField("vino de la tarjeta de", max_length=80, blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default="nuevo")
    notes = models.TextField("notas internas", blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "solicitud de demo"
        verbose_name_plural = "solicitudes de demo"

    def __str__(self):
        return f"{self.business_name} ({self.name})"

    @property
    def whatsapp_digits(self):
        digits = "".join(ch for ch in self.phone if ch.isdigit())
        if len(digits) == 10 and digits.startswith("3"):  # Colombian mobile without country code
            digits = "57" + digits
        return digits
