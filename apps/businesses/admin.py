from django.contrib import admin

from .models import Business, Membership, StaffInvite


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0
    raw_id_fields = ["user"]


@admin.register(Business)
class BusinessAdmin(admin.ModelAdmin):
    list_display = [
        "name",
        "slug",
        "category",
        "city",
        "owner",
        "members_count",
        "is_active",
        "created_at",
    ]
    list_filter = ["category", "is_active"]
    list_editable = ["is_active"]
    search_fields = ["name", "slug", "owner__email"]
    inlines = [MembershipInline]
    actions = ["suspend", "activate"]

    def get_queryset(self, request):
        from django.db.models import Count

        return super().get_queryset(request).annotate(_members=Count("members"))

    @admin.display(description="Clientes", ordering="_members")
    def members_count(self, obj):
        return obj._members

    @admin.action(description="Suspender negocios seleccionados")
    def suspend(self, request, queryset):
        queryset.update(is_active=False)

    @admin.action(description="Activar negocios seleccionados")
    def activate(self, request, queryset):
        queryset.update(is_active=True)


@admin.register(StaffInvite)
class StaffInviteAdmin(admin.ModelAdmin):
    list_display = ["email", "business", "role", "expires_at", "accepted_at"]
