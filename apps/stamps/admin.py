from django.contrib import admin

from .models import CardEvent


@admin.register(CardEvent)
class CardEventAdmin(admin.ModelAdmin):
    list_display = ["created_at", "business", "member", "kind", "stamps_delta", "staff"]
    list_filter = ["kind", "business"]
    raw_id_fields = ["member", "staff"]
