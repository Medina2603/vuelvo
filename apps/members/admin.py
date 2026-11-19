from django.contrib import admin

from .models import Member


@admin.register(Member)
class MemberAdmin(admin.ModelAdmin):
    list_display = ["name", "email", "business", "current_stamps", "total_visits", "last_visit_at"]
    list_filter = ["business", "source", "is_active"]
    search_fields = ["name", "email", "short_code"]
    readonly_fields = ["serial_number", "short_code", "apple_auth_token"]
