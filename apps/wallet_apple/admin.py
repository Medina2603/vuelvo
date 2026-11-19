from django.contrib import admin

from .models import AppleDeviceRegistration


@admin.register(AppleDeviceRegistration)
class AppleDeviceRegistrationAdmin(admin.ModelAdmin):
    list_display = ["device_library_identifier", "member", "created_at"]
    raw_id_fields = ["member"]
