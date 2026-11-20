from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .forms import BusinessSettingsForm, InviteForm, OnboardingBusinessForm
from .middleware import SESSION_KEY
from .models import Membership, StaffInvite
from .permissions import owner_required
from .services import InviteError, create_business, invite_staff, remove_member_access


@login_required
def onboarding(request):
    """Step 1 of the wizard: create the business. Steps 2-3 are the editor and publish pages."""
    from django.conf import settings

    if not settings.PUBLIC_SIGNUP and not request.user.is_staff:
        # Accounts are created by the platform owner; users without a business just wait.
        return render(request, "businesses/no_business.html", status=403)
    form = OnboardingBusinessForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        business = create_business(request.user, **form.cleaned_data)
        request.session[SESSION_KEY] = str(business.id)
        messages.success(request, "¡Listo! Ahora diseña tu tarjeta.")
        return redirect("/app/tarjeta/?paso=2")
    return render(request, "businesses/onboarding.html", {"form": form, "step": 1})


@login_required
@require_POST
def switch_business(request, business_id):
    membership = get_object_or_404(Membership, user=request.user, business_id=business_id)
    request.session[SESSION_KEY] = str(membership.business_id)
    return redirect("dashboard:home")


@owner_required
def settings_view(request):
    business = request.business
    form = BusinessSettingsForm(request.POST or None, request.FILES or None, instance=business)
    if request.method == "POST" and form.is_valid():
        from apps.core.images import optimize_logo

        business = form.save(commit=False)
        if "logo" in form.changed_data and business.logo:
            business.logo = optimize_logo(business.logo)
            business.save()
            business.refresh_logo_flag()
        business.save()
        from apps.stamps.services import refresh_program_passes

        refresh_program_passes(business.program)
        messages.success(request, "Guardamos los datos de tu negocio.")
        return redirect("businesses:settings")
    return render(request, "businesses/settings.html", {"form": form})


@owner_required
def team(request):
    business = request.business
    form = InviteForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"].lower()
        if business.memberships.filter(user__email__iexact=email).exists():
            messages.info(request, "Esa persona ya hace parte de tu equipo.")
        else:
            invite_staff(business, invited_by=request.user, **form.cleaned_data)
            messages.success(request, f"Enviamos la invitación a {email}.")
        return redirect("businesses:team")
    ctx = {
        "form": form,
        "memberships": business.memberships.select_related("user").order_by("created_at"),
        "invites": StaffInvite.objects.filter(business=business, accepted_at__isnull=True),
    }
    return render(request, "businesses/team.html", ctx)


@owner_required
@require_POST
def remove_access(request, membership_id):
    try:
        remove_member_access(request.business, membership_id)
        messages.success(request, "Quitamos el acceso.")
    except Membership.DoesNotExist:
        messages.error(request, "No encontramos esa persona en tu equipo.")
    except InviteError as exc:
        messages.error(request, str(exc))
    return redirect("businesses:team")


@owner_required
@require_POST
def cancel_invite(request, invite_id):
    StaffInvite.objects.filter(business=request.business, id=invite_id).delete()
    messages.success(request, "Invitación cancelada.")
    return redirect("businesses:team")
