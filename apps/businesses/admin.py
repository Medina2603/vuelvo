from django.contrib import admin

from .models import Business, Membership, StaffInvite


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0
    raw_id_fields = ["user"]


@admin.register(Business)
class BusinessAdmin(admin.ModelAdmin):
    list_display = ["name", "slug", "category", "city", "owner", "is_active", "created_at"]
    list_filter = ["category", "is_active"]
    search_fields = ["name", "slug", "owner__email"]
    inlines = [MembershipInline]


@admin.register(StaffInvite)
class StaffInviteAdmin(admin.ModelAdmin):
    list_display = ["email", "business", "role", "expires_at", "accepted_at"]
