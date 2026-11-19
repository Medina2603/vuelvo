from django.conf import settings
from django.db import models

from apps.core.models import TimeStampedModel


class CardEvent(TimeStampedModel):
    WELCOME = "welcome"
    STAMP = "stamp"
    REDEEM = "redeem"
    ADJUST = "adjust"
    EXPIRE = "expire"
    KIND_CHOICES = [
        (WELCOME, "Bienvenida"),
        (STAMP, "Sello"),
        (REDEEM, "Canje"),
        (ADJUST, "Ajuste manual"),
        (EXPIRE, "Premio vencido"),
    ]

    member = models.ForeignKey("members.Member", on_delete=models.CASCADE, related_name="events")
    business = models.ForeignKey(
        "businesses.Business", on_delete=models.CASCADE, related_name="events"
    )
    staff = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True
    )
    kind = models.CharField(max_length=10, choices=KIND_CHOICES)
    stamps_delta = models.IntegerField(default=0)
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["business", "kind", "created_at"])]

    def __str__(self):
        return f"{self.get_kind_display()} {self.stamps_delta:+d} · {self.member_id}"

    def save(self, *args, **kwargs):
        if not self.created_at:
            from django.utils import timezone

            self.created_at = timezone.now()
        super().save(*args, **kwargs)
