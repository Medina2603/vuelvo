from django.db import models

from apps.core.models import TimeStampedModel


class AppleDeviceRegistration(TimeStampedModel):
    device_library_identifier = models.CharField(max_length=128, db_index=True)
    push_token = models.CharField(max_length=256)
    member = models.ForeignKey(
        "members.Member", on_delete=models.CASCADE, related_name="apple_registrations"
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["device_library_identifier", "member"], name="unique_apple_device_member"
            )
        ]
