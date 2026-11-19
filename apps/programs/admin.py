from django.contrib import admin

from .models import LoyaltyProgram


@admin.register(LoyaltyProgram)
class LoyaltyProgramAdmin(admin.ModelAdmin):
    list_display = ["name", "business", "stamps_required", "reward_title", "design_version"]
    search_fields = ["name", "business__name"]
