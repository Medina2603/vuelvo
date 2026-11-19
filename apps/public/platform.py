"""Platform owner area (/plataforma/): demo requests, client accounts and billing. Staff only."""

from django.conf import settings
from django.contrib import messages
from django.contrib.admin.views.decorators import staff_member_required
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.businesses.models import Business

from .forms import BillingForm, NewClientForm, PaymentForm, SetPasswordForm
from .models import Lead
from .services import create_client, platform_stats, register_payment, set_owner_password

staff_required = staff_member_required(login_url="accounts:login")


def _login_url():
    return settings.SITE_URL + reverse("accounts:login")


@staff_required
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
        data = form.cleaned_data
        business, url = create_client(**data, by=request.user)
        created = {
            "business": business,
            "email": data["owner_email"].lower(),
            "password": data["password"],
            "login_url": _login_url(),
            "join_url": settings.SITE_URL + reverse("members:join", args=[business.slug]),
        }
        messages.success(request, f"Creamos {business.name}. Copia los datos de acceso.")
        form = NewClientForm()
    q = request.GET.get("q", "").strip()
    businesses = Business.objects.select_related("owner").annotate(n_members=Count("members"))
    if q:
        businesses = businesses.filter(Q(name__icontains=q) | Q(owner__email__icontains=q))
    ctx = {
        "form": form,
        "created": created,
        "stats": platform_stats(),
        "leads": Lead.objects.exclude(status__in=["cliente", "descartado"])[:50],
        "businesses": businesses.order_by("-is_active", "paid_until", "-created_at")[:300],
        "lead": lead,
        "q": q,
    }
    return render(request, "platform/home.html", ctx)


@staff_required
def business_detail(request, business_id):
    business = get_object_or_404(
        Business.objects.select_related("owner").annotate(n_members=Count("members")),
        pk=business_id,
    )
    action = request.POST.get("action")
    pwd_form = SetPasswordForm(request.POST if action == "password" else None)
    pay_form = PaymentForm(
        request.POST if action == "payment" else None,
        initial={"amount": business.monthly_price or None, "months": 1},
    )
    bill_form = BillingForm(
        request.POST if action == "billing" else None,
        initial={"monthly_price": business.monthly_price, "billing_notes": business.billing_notes},
    )
    new_password = None
    if request.method == "POST":
        if action == "password" and pwd_form.is_valid():
            new_password = pwd_form.cleaned_data["password"]
            set_owner_password(business.owner, new_password)
            messages.success(request, "Contraseña actualizada. Envíasela al dueño.")
        elif action == "payment" and pay_form.is_valid():
            p = register_payment(business, by=request.user, **pay_form.cleaned_data)
            messages.success(
                request, f"Pago registrado. Queda al día hasta el {p.period_end:%d/%m/%Y}."
            )
            return redirect("platform:business", business_id=business.pk)
        elif action == "billing" and bill_form.is_valid():
            business.monthly_price = bill_form.cleaned_data["monthly_price"]
            business.billing_notes = bill_form.cleaned_data["billing_notes"]
            business.save(update_fields=["monthly_price", "billing_notes", "updated_at"])
            messages.success(request, "Datos de cobro guardados.")
            return redirect("platform:business", business_id=business.pk)
    ctx = {
        "b": business,
        "pwd_form": pwd_form,
        "pay_form": pay_form,
        "bill_form": bill_form,
        "new_password": new_password,
        "login_url": _login_url(),
        "payments": business.payments.select_related("registered_by")[:50],
        "team": business.memberships.select_related("user"),
        "join_url": settings.SITE_URL + reverse("members:join", args=[business.slug]),
    }
    return render(request, "platform/business.html", ctx)


@staff_required
@require_POST
def lead_status(request, lead_id):
    lead = get_object_or_404(Lead, pk=lead_id)
    status = request.POST.get("status")
    if status in dict(Lead.STATUS_CHOICES):
        lead.status = status
        lead.save(update_fields=["status", "updated_at"])
    return redirect("platform:home")


@staff_required
@require_POST
def toggle_business(request, business_id):
    business = get_object_or_404(Business, pk=business_id)
    business.is_active = not business.is_active
    business.save(update_fields=["is_active", "updated_at"])
    state = "activado" if business.is_active else "suspendido"
    messages.success(request, f"{business.name} quedó {state}.")
    return redirect(request.POST.get("next") or "platform:home")
