from django.contrib import admin

from .models import Lead


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = [
        "business_name",
        "name",
        "category",
        "city",
        "phone",
        "preference",
        "status",
        "created_at",
    ]
    list_filter = ["status", "preference", "category"]
    list_editable = ["status"]
    search_fields = ["business_name", "name", "phone", "email", "city"]
