"""Platform owner panel (/plataforma/): subscribed clients, billing and demo requests.

Separate from the businesses' app. "Clients" here are the businesses that pay for the service,
not the end customers who collect stamps.
"""

from django.conf import settings
from django.contrib import messages
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.businesses.models import Business, Payment

from .forms import BillingForm, NewClientForm, PaymentForm, SetPasswordForm
from .models import Lead
from .services import (
    create_client,
    platform_stats,
    register_payment,
    reminder_text,
    revenue_by_month,
    set_owner_password,
)


def staff_required(view):
    """Anonymous → login. Logged in but not an admin → 403 (never a login redirect loop)."""
    from functools import wraps

    from django.contrib.auth.views import redirect_to_login
    from django.core.exceptions import PermissionDenied

    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        if not (request.user.is_active and request.user.is_staff):
            raise PermissionDenied("Esta sección es solo para la administración de Vuelvo.")
        return view(request, *args, **kwargs)

    return wrapper


FILTERS = {
    "": "Todos",
    "al_dia": "Al día",
    "por_vencer": "Por vencer",
    "vencido": "Vencidos",
    "sin_pago": "Sin pagos",
    "suspendido": "Suspendidos",
}


def _safe_next(request, fallback):
    """Only follow `next` if it points to this site."""
    from django.utils.http import url_has_allowed_host_and_scheme

    nxt = request.POST.get("next", "")
    if nxt and url_has_allowed_host_and_scheme(nxt, {request.get_host()}, request.is_secure()):
        return nxt
    return fallback


def _login_url():
    return settings.SITE_URL + reverse("accounts:login")


def _join_url(business):
    return settings.SITE_URL + reverse("members:join", args=[business.slug])


def _with_reminders(businesses):
    for b in businesses:
        due = b.billing_status in ("vencido", "por_vencer")
        b.reminder_text = reminder_text(b) if due and b.owner_whatsapp_digits else ""
    return businesses


@staff_required
def home(request):
    today = timezone.localdate()
    attention = list(
        Business.objects.select_related("owner")
        .filter(is_active=True, paid_until__lte=today + timezone.timedelta(days=5))
        .order_by("paid_until")[:10]
    )
    ctx = {
        "stats": platform_stats(),
        "revenue": revenue_by_month(6),
        "attention": _with_reminders(attention),
        "leads": Lead.objects.filter(status="nuevo")[:5],
        "recent_payments": Payment.objects.select_related("business")[:6],
        "price_changes": Business.objects.filter(price_change_on__isnull=False).order_by(
            "price_change_on"
        )[:8],
        "section": "home",
    }
    return render(request, "platform/home.html", ctx)


@staff_required
def clients(request):
    q = request.GET.get("q", "").strip()
    flt = request.GET.get("estado", "")
    qs = Business.objects.select_related("owner").order_by("-is_active", "paid_until", "name")
    if q:
        qs = qs.filter(Q(name__icontains=q) | Q(owner__email__icontains=q) | Q(city__icontains=q))
    items = list(qs[:500])
    if flt == "suspendido":
        items = [b for b in items if not b.is_active]
    elif flt:
        items = [b for b in items if b.is_active and b.billing_status == flt]
    ctx = {
        "clients": _with_reminders(items),
        "q": q,
        "estado": flt,
        "filters": FILTERS,
        "section": "clients",
    }
    return render(request, "platform/clients.html", ctx)


@staff_required
def new_client(request):
    initial = {}
    lead = None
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
                "monthly_price": {"promo_noviembre": 40000, "mensual": 59900}.get(lead.plan),
            }
    form = NewClientForm(request.POST or None, initial=initial)
    created = None
    if request.method == "POST" and form.is_valid():
        data = form.cleaned_data
        business, _url = create_client(**data, by=request.user)
        created = {
            "business": business,
            "email": data["owner_email"].lower(),
            "password": data["password"],
            "phone": business.owner_whatsapp_digits,
        }
        messages.success(request, f"Creamos {business.name}. Copia los datos de acceso.")
        form = NewClientForm()
    ctx = {
        "form": form,
        "created": created,
        "lead": lead,
        "login_url": _login_url(),
        "join_url": _join_url(created["business"]) if created else "",
        "section": "new",
    }
    return render(request, "platform/new_client.html", ctx)


@staff_required
def business_detail(request, business_id):
    business = get_object_or_404(Business.objects.select_related("owner"), pk=business_id)
    action = request.POST.get("action")
    pwd_form = SetPasswordForm(request.POST if action == "password" else None)
    pay_form = PaymentForm(
        request.POST if action == "payment" else None,
        initial={"amount": business.monthly_price or None, "months": business.billing_months},
    )
    bill_form = BillingForm(
        request.POST if action == "billing" else None,
        initial={
            "monthly_price": business.monthly_price,
            "billing_months": business.billing_months,
            "billing_notes": business.billing_notes,
            "owner_whatsapp": business.owner_whatsapp,
        },
    )
    new_password = None
    if request.method == "POST":
        if action == "password" and pwd_form.is_valid():
            new_password = pwd_form.cleaned_data["password"]
            set_owner_password(business.owner, new_password)
            messages.success(request, "Contraseña actualizada. Envíasela al dueño.")
        elif action == "payment" and pay_form.is_valid():
            p = register_payment(business, by=request.user, **pay_form.cleaned_data)
            messages.success(request, f"Pago registrado. Al día hasta el {p.period_end:%d/%m/%Y}.")
            return redirect("platform:business", business_id=business.pk)
        elif action == "billing" and bill_form.is_valid():
            business.monthly_price = bill_form.cleaned_data["monthly_price"]
            business.billing_months = bill_form.cleaned_data["billing_months"]
            business.billing_notes = bill_form.cleaned_data["billing_notes"]
            business.owner_whatsapp = bill_form.cleaned_data["owner_whatsapp"].strip()
            business.save(
                update_fields=[
                    "monthly_price",
                    "billing_months",
                    "billing_notes",
                    "owner_whatsapp",
                    "updated_at",
                ]
            )
            messages.success(request, "Datos de cobro guardados.")
            return redirect("platform:business", business_id=business.pk)
    business.reminder_text = reminder_text(business) if business.owner_whatsapp_digits else ""
    ctx = {
        "b": business,
        "pwd_form": pwd_form,
        "pay_form": pay_form,
        "bill_form": bill_form,
        "new_password": new_password,
        "login_url": _login_url(),
        "join_url": _join_url(business),
        "payments": business.payments.select_related("registered_by")[:50],
        "team": business.memberships.select_related("user"),
        "section": "clients",
    }
    return render(request, "platform/business.html", ctx)


@staff_required
@require_POST
def google_sync(request, business_id):
    """Create/update the business's Google Wallet class right now (also checks credentials)."""
    business = get_object_or_404(Business.objects.select_related("program"), pk=business_id)
    if not settings.GOOGLE_WALLET_ENABLED:
        messages.error(request, "Google Wallet no está configurado.")
        return redirect("platform:business", business_id=business.pk)
    from apps.wallet_google.services import upsert_class

    try:
        class_id = upsert_class(business.program)
        messages.success(request, f"Listo: la tarjeta de Google Wallet existe ({class_id}).")
    except Exception as exc:  # show the real reason to the admin
        messages.error(request, f"Google Wallet respondió con un error: {exc}"[:300])
    return redirect("platform:business", business_id=business.pk)


@staff_required
def leads(request):
    ctx = {"leads": Lead.objects.all()[:200], "section": "leads"}
    return render(request, "platform/leads.html", ctx)


@staff_required
def payments(request):
    ctx = {
        "payments": Payment.objects.select_related("business", "registered_by")[:300],
        "section": "payments",
        "stats": platform_stats(),
    }
    return render(request, "platform/payments.html", ctx)


@staff_required
@require_POST
def lead_status(request, lead_id):
    lead = get_object_or_404(Lead, pk=lead_id)
    status = request.POST.get("status")
    if status in dict(Lead.STATUS_CHOICES):
        lead.status = status
        lead.save(update_fields=["status", "updated_at"])
    return redirect(_safe_next(request, "platform:leads"))


@staff_required
@require_POST
def toggle_business(request, business_id):
    business = get_object_or_404(Business, pk=business_id)
    business.is_active = not business.is_active
    business.save(update_fields=["is_active", "updated_at"])
    state = "activado" if business.is_active else "suspendido"
    messages.success(request, f"{business.name} quedó {state}.")
    return redirect(_safe_next(request, "platform:clients"))
