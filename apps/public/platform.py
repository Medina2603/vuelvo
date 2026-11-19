"""Platform owner area (/plataforma/): demo requests and client accounts. Staff users only."""

from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from apps.businesses.models import Business

from .forms import NewClientForm
from .models import Lead
from .services import create_client


@staff_member_required(login_url="accounts:login")
def home(request):
    lead = None
    initial = {}
    if request.GET.get("lead"):
        lead = Lead.objects.filter(pk=request.GET["lead"]).first()
        if lead:
            initial = {
                "owner_name": lead.name,
                "owner_email": lead.email,
                "business_name": lead.business_name,
                "category": lead.category,
                "city": lead.city,
                "lead": lead.pk,
            }
    form = NewClientForm(request.POST or None, initial=initial)
    created = None
    if request.method == "POST" and form.is_valid():
        business, url = create_client(**form.cleaned_data)
        created = {"business": business, "url": url, "email": form.cleaned_data["owner_email"]}
        messages.success(request, f"Creamos {business.name}. Le enviamos el acceso por correo.")
        form = NewClientForm()
    ctx = {
        "form": form,
        "created": created,
        "leads": Lead.objects.exclude(status__in=["cliente", "descartado"])[:50],
        "businesses": Business.objects.select_related("owner")
        .annotate(n_members=Count("members"))
        .order_by("-created_at")[:200],
        "lead": lead,
    }
    return render(request, "platform/home.html", ctx)


@staff_member_required(login_url="accounts:login")
@require_POST
def lead_status(request, lead_id):
    lead = get_object_or_404(Lead, pk=lead_id)
    status = request.POST.get("status")
    if status in dict(Lead.STATUS_CHOICES):
        lead.status = status
        lead.save(update_fields=["status", "updated_at"])
    return redirect("platform:home")


@staff_member_required(login_url="accounts:login")
@require_POST
def toggle_business(request, business_id):
    business = get_object_or_404(Business, pk=business_id)
    business.is_active = not business.is_active
    business.save(update_fields=["is_active", "updated_at"])
    state = "activado" if business.is_active else "suspendido"
    messages.success(request, f"{business.name} quedó {state}.")
    return redirect("platform:home")
