import uuid

from django.db import models
from django.urls import reverse

from apps.core.codes import random_short_code, random_token
from apps.core.models import TimeStampedModel


def _auth_token():
    return random_token(32)  # ~43 chars, PassKit requires >= 16


class Member(TimeStampedModel):
    SOURCE_CHOICES = [("poster", "Póster"), ("link", "Enlace"), ("staff", "Mostrador")]

    business = models.ForeignKey(
        "businesses.Business", on_delete=models.CASCADE, related_name="members"
    )
    program = models.ForeignKey(
        "programs.LoyaltyProgram", on_delete=models.CASCADE, related_name="members"
    )
    name = models.CharField("nombre", max_length=80)
    email = models.EmailField("correo")
    phone = models.CharField("celular", max_length=30, blank=True)
    consent_at = models.DateTimeField(null=True, blank=True)
    marketing_opt_in = models.BooleanField(default=False)
    source = models.CharField(max_length=10, choices=SOURCE_CHOICES, default="poster")

    serial_number = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    short_code = models.CharField(max_length=10, unique=True, default=random_short_code)
    apple_auth_token = models.CharField(max_length=64, default=_auth_token)

    current_stamps = models.PositiveIntegerField(default=0)
    total_stamps = models.PositiveIntegerField(default=0)
    total_visits = models.PositiveIntegerField(default=0)
    rewards_earned = models.PositiveIntegerField(default=0)
    rewards_redeemed = models.PositiveIntegerField(default=0)
    reward_available_at = models.DateTimeField(null=True, blank=True)
    first_visit_at = models.DateTimeField(null=True, blank=True)
    last_visit_at = models.DateTimeField(null=True, blank=True)
    pass_updated_at = models.DateTimeField(auto_now_add=True)
    google_object_id = models.CharField(max_length=200, blank=True)
    # Welcome stamps are credited on the first in-store visit (anti-abuse), not at signup.
    welcome_pending = models.PositiveSmallIntegerField(default=0)
    walletwallet_serial = models.CharField(max_length=64, blank=True)
    walletwallet_url = models.URLField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["program", "email"], name="unique_member_email")
        ]
        indexes = [models.Index(fields=["business", "last_visit_at"])]

    def __str__(self):
        return f"{self.name} ({self.short_code})"

    def save(self, *args, **kwargs):
        # Store phones as digits only so exact lookups work however they were typed.
        self.phone = "".join(ch for ch in (self.phone or "") if ch.isdigit())[:30]
        super().save(*args, **kwargs)

    @property
    def rewards_available(self) -> int:
        return self.current_stamps // self.program.stamps_required

    @property
    def stamps_in_card(self) -> int:
        """Stamps drawn on the card: a full card while a reward is waiting, else the leftovers."""
        req = self.program.stamps_required
        if self.current_stamps >= req:
            return req
        return self.current_stamps

    @property
    def extra_stamps(self) -> int:
        """Stamps already counting towards the next card while a reward is pending."""
        req = self.program.stamps_required
        return self.current_stamps - req if self.current_stamps >= req else 0

    @property
    def stamps_missing(self) -> int:
        return self.program.stamps_required - self.stamps_in_card

    @property
    def progress_label(self) -> str:
        return f"{self.stamps_in_card}/{self.program.stamps_required}"

    @property
    def missing_label(self) -> str:
        if self.rewards_available:
            return "¡Premio listo!"
        n = self.stamps_missing
        return f"{n} sello" if n == 1 else f"{n} sellos"

    @property
    def qr_message(self) -> str:
        return f"SC1:{self.short_code}"

    def card_url(self, absolute=True) -> str:
        from .tokens import card_token

        path = reverse("members:card", args=[self.serial_number]) + f"?t={card_token(self)}"
        if absolute:
            from django.conf import settings

            return settings.SITE_URL + path
        return path
