"""Platform owner panel (/plataforma/): subscribed clients, billing and demo requests.

Separate from the businesses' app. "Clients" here are the businesses that pay for the service,
not the end customers who collect stamps.
"""

from django.conf import settings
from django.contrib import messages
from django.db.models import Max, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.businesses.models import PAYMENT_METHODS, Business, Payment

from .forms import (
    BillingForm,
    EditPaymentForm,
    NewClientForm,
    PaymentForm,
    SetPasswordForm,
    VoidPaymentForm,
)
from .models import Lead
from .services import (
    create_client,
    platform_stats,
    register_payment,
    reminder_text,
    revenue_by_month,
    set_owner_password,
    upcoming_charges,
    update_payment,
    void_payment,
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
        "upcoming": upcoming_charges(30),
        "revenue": revenue_by_month(6),
        "attention": _with_reminders(attention),
        "leads": Lead.objects.filter(status="nuevo")[:5],
        "recent_payments": Payment.objects.filter(voided_at__isnull=True).select_related(
            "business"
        )[:6],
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
    valid = Q(payments__voided_at__isnull=True)
    qs = qs.annotate(
        total_paid=Sum("payments__amount", filter=valid),
        last_paid_on=Max("payments__paid_on", filter=valid),
    )
    items = list(qs[:500])
    if flt == "suspendido":
        items = [b for b in items if not b.is_active]
    elif flt:
        items = [b for b in items if b.is_active and b.billing_status == flt]
    if request.GET.get("formato") == "csv":
        return _csv(
            "clientes",
            [
                "Negocio",
                "Dueño",
                "Correo",
                "WhatsApp",
                "Ciudad",
                "Cliente desde",
                "Periodo",
                "Valor del plan",
                "Pagado hasta",
                "Estado",
                "Último pago",
                "Total pagado",
            ],
            [
                [
                    b.name,
                    b.owner.first_name,
                    b.owner.email,
                    b.owner_whatsapp,
                    b.city,
                    b.plan_started_on or "",
                    b.get_billing_months_display(),
                    b.monthly_price,
                    b.paid_until or "",
                    "Suspendido" if not b.is_active else STATUS_LABELS[b.billing_status],
                    b.last_paid_on or "",
                    b.total_paid or 0,
                ]
                for b in items
            ],
        )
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
        initial={
            "amount": business.monthly_price or None,
            "months": business.billing_months,
            "paid_on": timezone.localdate(),
        },
    )
    bill_form = BillingForm(
        request.POST if action == "billing" else None,
        initial={
            "monthly_price": business.monthly_price,
            "billing_months": business.billing_months,
            "plan_started_on": business.plan_started_on,
            "paid_until": business.paid_until,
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
            business.plan_started_on = bill_form.cleaned_data["plan_started_on"]
            if bill_form.cleaned_data["paid_until"]:  # blank keeps the date the payments set
                business.paid_until = bill_form.cleaned_data["paid_until"]
            business.billing_notes = bill_form.cleaned_data["billing_notes"]
            business.owner_whatsapp = bill_form.cleaned_data["owner_whatsapp"].strip()
            business.save(
                update_fields=[
                    "monthly_price",
                    "billing_months",
                    "plan_started_on",
                    "paid_until",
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
    q = request.GET.get("q", "").strip()
    month = request.GET.get("mes", "")  # "YYYY-MM"
    method = request.GET.get("medio", "")
    qs = Payment.objects.select_related("business", "registered_by")
    if q:
        qs = qs.filter(business__name__icontains=q)
    if method:
        qs = qs.filter(method=method)
    if month:
        try:
            year, mm = (int(x) for x in month.split("-"))
            qs = qs.filter(paid_on__year=year, paid_on__month=mm)
        except ValueError:
            month = ""
    if request.GET.get("formato") == "csv":
        return _csv(
            "pagos",
            [
                "Fecha de pago",
                "Negocio",
                "Valor",
                "Medio",
                "Cubre hasta",
                "Nota",
                "Registrado",
                "Estado",
            ],
            [
                [
                    p.paid_on,
                    p.business.name,
                    p.amount,
                    p.get_method_display(),
                    p.period_end,
                    p.note,
                    timezone.localtime(p.created_at).strftime("%Y-%m-%d %H:%M"),
                    f"Anulado: {p.void_reason}" if p.is_voided else "Válido",
                ]
                for p in qs[:5000]
            ],
        )
    filtered = bool(q or month or method)
    ctx = {
        "payments": qs[:300],
        "filtered_total": (
            qs.filter(voided_at__isnull=True).aggregate(s=Sum("amount"))["s"] or 0
            if filtered
            else None
        ),
        "filtered_count": qs.count() if filtered else None,
        "q": q,
        "mes": month,
        "medio": method,
        "methods": PAYMENT_METHODS,
        "section": "payments",
        "stats": platform_stats(),
    }
    return render(request, "platform/payments.html", ctx)


@staff_required
def payment_edit(request, payment_id):
    payment = get_object_or_404(Payment.objects.select_related("business"), pk=payment_id)
    business = payment.business
    back = reverse("platform:business", args=[business.pk])
    is_wompi = payment.method == "wompi"
    action = request.POST.get("action")
    form = EditPaymentForm(
        request.POST if action == "edit" else None,
        initial={
            "amount": payment.amount,
            "paid_on": payment.paid_on,
            "method": payment.method,
            "period_end": payment.period_end,
            "note": payment.note,
        },
    )
    void_form = VoidPaymentForm(request.POST if action == "void" else None)
    if request.method == "POST" and not payment.is_voided:
        if action == "edit" and not is_wompi and form.is_valid():
            update_payment(payment, **form.cleaned_data)
            messages.success(request, "Pago corregido.")
            return redirect(back)
        if action == "void" and void_form.is_valid():
            clean = void_payment(payment, reason=void_form.cleaned_data["reason"], by=request.user)
            business.refresh_from_db()
            until = business.paid_until.strftime("%d/%m/%Y") if business.paid_until else "sin pagos"
            if clean:
                messages.success(request, f"Pago anulado. Ahora queda pagado hasta: {until}.")
            else:
                messages.warning(
                    request,
                    f"Pago anulado. Hay pagos posteriores: revisa «Pagado hasta» ({until}) "
                    "en Datos de cobro.",
                )
            return redirect(back)
    ctx = {
        "p": payment,
        "b": business,
        "form": form,
        "void_form": void_form,
        "is_wompi": is_wompi,
        "section": "payments",
    }
    return render(request, "platform/payment_edit.html", ctx)


STATUS_LABELS = {
    "al_dia": "Al día",
    "por_vencer": "Por vencer",
    "vencido": "Vencido",
    "sin_pago": "Sin pagos",
}


def _csv(name: str, header: list, rows: list) -> HttpResponse:
    """Spreadsheet download (UTF-8 with BOM and ';' so Excel in Spanish opens it right)."""
    import csv

    response = HttpResponse(content_type="text/csv; charset=utf-8")
    stamp = timezone.localdate().isoformat()
    response["Content-Disposition"] = f'attachment; filename="vuelvo-{name}-{stamp}.csv"'
    response.write("\ufeff")
    writer = csv.writer(response, delimiter=";")
    writer.writerow(header)
    for row in rows:
        writer.writerow([_safe_cell(v) for v in row])
    return response


def _safe_cell(value):
    """Stop spreadsheet formula injection from names typed by clients."""
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@") else value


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
