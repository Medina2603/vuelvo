"""Private client management views (panel). Every query is scoped to request.business."""

import csv
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.contrib import messages
from django.core.paginator import Paginator
from django.db.models import F, Q
from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.businesses.permissions import business_required, owner_required
from apps.stamps.services import StampError, adjust_stamps

from .forms import AdjustForm
from .models import Member
from .services import delete_member, send_card_email_async

FILTERS = {
    "premio": "Con premio",
    "riesgo": "En riesgo",
    "nuevos": "Nuevos (30 días)",
}


def filtered_members(business, q="", flt=""):
    qs = Member.objects.filter(business=business, is_active=True).select_related("program")
    if q:
        digits = "".join(ch for ch in q if ch.isdigit())
        cond = Q(name__icontains=q) | Q(email__icontains=q) | Q(short_code__iexact=q.strip())
        if len(digits) >= 4:
            cond |= Q(phone__contains=digits)
        qs = qs.filter(cond)
    now = timezone.now()
    if flt == "premio":
        qs = qs.filter(current_stamps__gte=F("program__stamps_required"))
    elif flt == "riesgo":
        qs = qs.filter(total_visits__gte=3, last_visit_at__lt=now - timedelta(days=30))
    elif flt == "nuevos":
        qs = qs.filter(created_at__gte=now - timedelta(days=30))
    return qs


@business_required
def member_list(request):
    q = request.GET.get("q", "").strip()
    flt = request.GET.get("filtro", "")
    qs = filtered_members(request.business, q, flt).order_by(
        F("last_visit_at").desc(nulls_last=True)
    )
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    ctx = {"page": page, "q": q, "filtro": flt, "filters": FILTERS, "total": qs.count()}
    template = "members/_list_rows.html" if request.htmx else "members/list.html"
    return render(request, template, ctx)


@business_required
def member_detail(request, member_id):
    member = get_object_or_404(
        Member.objects.select_related("program"), pk=member_id, business=request.business
    )
    events = member.events.select_related("staff").order_by("-created_at")[:100]
    ctx = {"member": member, "events": events, "adjust_form": AdjustForm()}
    return render(request, "members/detail.html", ctx)


@owner_required
@require_POST
def member_adjust(request, member_id):
    member = get_object_or_404(Member, pk=member_id, business=request.business)
    form = AdjustForm(request.POST)
    if form.is_valid():
        try:
            adjust_stamps(member, staff=request.user, **form.cleaned_data)
            messages.success(request, "Ajuste guardado.")
        except StampError as exc:
            messages.error(request, str(exc))
    else:
        messages.error(request, "Escribe la cantidad y el motivo del ajuste.")
    return redirect("members_app:detail", member_id=member.pk)


@business_required
@require_POST
def member_resend(request, member_id):
    member = get_object_or_404(Member, pk=member_id, business=request.business, is_active=True)
    send_card_email_async(member)
    messages.success(request, f"Reenviamos la tarjeta a {member.email}.")
    return redirect("members_app:detail", member_id=member.pk)


@owner_required
@require_POST
def member_delete(request, member_id):
    member = get_object_or_404(Member, pk=member_id, business=request.business, is_active=True)
    delete_member(member, staff=request.user)
    messages.success(request, "Eliminamos los datos del cliente y revocamos su tarjeta.")
    return redirect("members_app:list")


class _Echo:
    def write(self, value):
        return value


@owner_required
def member_export(request):
    business = request.business
    tz = ZoneInfo(business.timezone)
    qs = filtered_members(business, request.GET.get("q", ""), request.GET.get("filtro", ""))

    def fmt(dt):
        return dt.astimezone(tz).strftime("%Y-%m-%d %H:%M") if dt else ""

    def rows():
        writer = csv.writer(_Echo())
        yield "﻿"  # BOM so Excel opens accents correctly
        yield writer.writerow(
            [
                "Nombre",
                "Correo",
                "Celular",
                "Código",
                "Sellos actuales",
                "Premios disponibles",
                "Visitas",
                "Premios canjeados",
                "Acepta promociones",
                "Origen",
                "Inscrito",
                "Última visita",
            ]
        )
        for m in qs.order_by("created_at").iterator():
            yield writer.writerow(
                [
                    m.name,
                    m.email,
                    m.phone,
                    m.short_code,
                    m.current_stamps,
                    m.rewards_available,
                    m.total_visits,
                    m.rewards_redeemed,
                    "Sí" if m.marketing_opt_in else "No",
                    m.get_source_display(),
                    fmt(m.created_at),
                    fmt(m.last_visit_at),
                ]
            )

    response = StreamingHttpResponse(rows(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="clientes-{business.slug}.csv"'
    return response
