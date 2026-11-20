from django.db import transaction
from django.db.models import F

from apps.stamps.services import refresh_program_passes


@transaction.atomic
def save_program(form, business):
    """Persist the editor form, bump design_version and queue an update of every pass."""
    program = form.save(commit=False)
    program.design_version = F("design_version") + 1
    program.save()
    program.refresh_from_db()
    logo = form.cleaned_data.get("logo")
    if logo:
        from apps.core.images import optimize_logo

        business.logo = optimize_logo(logo)
        business.save(update_fields=["logo", "updated_at"])
        business.refresh_logo_flag()
        business.save(update_fields=["logo_transparent"])
    refresh_program_passes(program)
    return program
