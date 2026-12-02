from django.conf import settings
from django.db import transaction
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from apps.accounts.models import User
from apps.businesses.services import create_business
from apps.core.mail import send_templated

from .models import Lead


def notify_new_lead(lead: Lead) -> None:
    if settings.CONTACT_EMAIL:
        send_templated(
            f"Nueva solicitud de demo: {lead.business_name}",
            "new_lead",
            {"lead": lead, "admin_url": settings.SITE_URL + "/plataforma/"},
            [settings.CONTACT_EMAIL],
        )


def password_setup_url(user: User) -> str:
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    from apps.accounts.tokens import welcome_token_generator

    token = welcome_token_generator.make_token(user)
    return settings.SITE_URL + reverse("accounts:password_reset_confirm", args=[uid, token])


def add_months(day, months: int):
    import calendar

    month = day.month - 1 + months
    year = day.year + month // 12
    month = month % 12 + 1
    return day.replace(
        year=year, month=month, day=min(day.day, calendar.monthrange(year, month)[1])
    )


PROMO_PRICE = 40000
PROMO_MONTHS = 2
REGULAR_PRICE = 59900


def apply_scheduled_price(business, today=None) -> bool:
    """Switch to the after-promo price once its date arrives. Returns True if it changed."""
    from django.utils import timezone

    today = today or timezone.localdate()
    if business.price_after and business.price_change_on and today >= business.price_change_on:
        business.monthly_price = business.price_after
        business.price_after = None
        business.price_change_on = None
        return True
    return False


def set_owner_password(user, password: str) -> None:
    """Platform owner sets a password; the owner is asked to change it on next login."""
    user.set_password(password)
    user.must_change_password = True
    user.save(update_fields=["password", "must_change_password"])


@transaction.atomic
def register_payment(
    business,
    *,
    amount: int,
    months: int | None = None,
    note: str = "",
    method: str = "",
    paid_on=None,
    by=None,
):
    from django.utils import timezone

    from apps.businesses.models import Payment

    today = timezone.localdate()
    apply_scheduled_price(business, today)
    start = business.paid_until if business.paid_until and business.paid_until > today else today
    period_end = add_months(start, months or business.billing_months or 1)
    payment = Payment.objects.create(
        business=business,
        amount=amount,
        period_end=period_end,
        note=note,
        method=method,
        paid_on=paid_on or today,
        registered_by=by,
    )
    business.paid_until = period_end
    business.is_active = True
    if not business.plan_started_on:
        business.plan_started_on = payment.paid_on
    business.save(
        update_fields=[
            "paid_until",
            "is_active",
            "plan_started_on",
            "monthly_price",
            "price_after",
            "price_change_on",
            "updated_at",
        ]
    )
    return payment


def update_payment(payment, *, amount, paid_on, method, note, period_end) -> None:
    """Fix a payment typed wrong. If it is the latest one, "pagado hasta" follows its new end."""
    business = payment.business
    was_latest = business.paid_until == payment.period_end
    payment.amount = amount
    payment.paid_on = paid_on
    payment.method = method
    payment.note = note
    payment.period_end = period_end
    payment.save(update_fields=["amount", "paid_on", "method", "note", "period_end", "updated_at"])
    if was_latest:
        business.paid_until = _latest_period_end(business)
        business.save(update_fields=["paid_until", "updated_at"])


@transaction.atomic
def void_payment(payment, *, reason: str = "", by=None) -> bool:
    """Void a payment and roll "pagado hasta" back to the latest payment still valid.

    Returns False when later payments exist: their dates were counted on top of this one,
    so the admin should check "pagado hasta" by hand.
    """
    from django.utils import timezone

    business = payment.business
    payment.voided_at = timezone.now()
    payment.voided_by = by
    payment.void_reason = reason
    payment.save(update_fields=["voided_at", "voided_by", "void_reason", "updated_at"])
    was_latest = business.paid_until is None or payment.period_end >= business.paid_until
    business.paid_until = _latest_period_end(business)
    business.save(update_fields=["paid_until", "updated_at"])
    return was_latest


def _latest_period_end(business):
    from django.db.models import Max

    return business.payments.filter(voided_at__isnull=True).aggregate(m=Max("period_end"))["m"]


def platform_stats() -> dict:
    from datetime import timedelta

    from django.db.models import Sum
    from django.utils import timezone

    from apps.businesses.models import Business, Payment

    active = Business.objects.filter(is_active=True)
    today = timezone.localdate()
    month_start = today.replace(day=1)
    return {
        "clients": active.count(),
        "suspended": Business.objects.filter(is_active=False).count(),
        "mrr": sum(b.monthly_equivalent for b in active.only("monthly_price", "billing_months")),
        "overdue": active.filter(paid_until__lt=today).count(),
        "due_soon": active.filter(
            paid_until__gte=today, paid_until__lte=today + timedelta(days=5)
        ).count(),
        "collected_month": Payment.objects.filter(
            paid_on__gte=month_start, voided_at__isnull=True
        ).aggregate(s=Sum("amount"))["s"]
        or 0,
        "leads": Lead.objects.filter(status="nuevo").count(),
    }


MONTHS_ES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]


def revenue_by_month(months: int = 6) -> list[dict]:
    """Collected per calendar month (oldest first) for the admin chart."""
    from django.db.models import Sum
    from django.db.models.functions import TruncMonth
    from django.utils import timezone

    from apps.businesses.models import Payment

    today = timezone.localdate()
    starts = []
    y, m = today.year, today.month
    for _ in range(months):
        starts.append((y, m))
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
    starts.reverse()
    first = starts[0]
    rows = (
        Payment.objects.filter(
            paid_on__gte=today.replace(year=first[0], month=first[1], day=1), voided_at__isnull=True
        )
        .annotate(month=TruncMonth("paid_on"))
        .values("month")
        .annotate(total=Sum("amount"))
    )
    totals = {(r["month"].year, r["month"].month): r["total"] or 0 for r in rows}
    peak = max(totals.values(), default=0) or 1
    return [
        {
            "label": MONTHS_ES[mm - 1],
            "value": totals.get((yy, mm), 0),
            "pct": round(totals.get((yy, mm), 0) * 100 / peak),
            "current": (yy, mm) == (today.year, today.month),
        }
        for yy, mm in starts
    ]


def upcoming_charges(days: int = 30, today=None) -> dict:
    """Active paying clients whose plan ends in the next `days` (or is already overdue)."""
    from django.utils import timezone

    from apps.businesses.models import Business
    from apps.businesses.wompi import effective_price

    today = today or timezone.localdate()
    items = list(
        Business.objects.select_related("owner")
        .filter(
            is_active=True,
            monthly_price__gt=0,
            paid_until__isnull=False,
            paid_until__lte=today + timezone.timedelta(days=days),
        )
        .order_by("paid_until", "name")
    )
    for b in items:
        b.expected = effective_price(b)
        b.days_left = (b.paid_until - today).days
        b.days_overdue = max(0, -b.days_left)
    return {"items": items, "total": sum(b.expected for b in items), "days": days}


def reminder_text(business) -> str:
    when = business.paid_until.strftime("%d/%m/%Y") if business.paid_until else ""
    verb = "venció" if business.billing_status == "vencido" else "vence"
    price = f"${business.monthly_price:,}".replace(",", ".")
    return (
        f"Hola {business.owner.first_name}! Te recordamos que la {business.period_name} de "
        f"{settings.APP_NAME} para {business.name} ({price}) {verb} el {when}. "
        "¿Te enviamos el link de pago?"
    )


@transaction.atomic
def create_client(
    *,
    owner_name,
    owner_email,
    business_name,
    category,
    city="",
    lead=None,
    password="",
    owner_whatsapp="",
    monthly_price=0,
    billing_months=1,
    first_payment=False,
    first_payment_method="",
    by=None,
):
    """Create (or reuse) the owner's user and a new business for them. Returns (business, url).

    If `password` is given the owner can log in right away (and is asked to change it). An email
    with a "choose your password" link is also attempted; the link is returned for WhatsApp.
    """
    email = owner_email.strip().lower()
    user = User.objects.filter(email__iexact=email).first()
    if user is None:
        user = User.objects.create_user(email, None, first_name=owner_name)
    if password:
        set_owner_password(user, password)
    business = create_business(user, name=business_name, category=category, city=city)
    if owner_whatsapp:
        business.owner_whatsapp = owner_whatsapp.strip()
        business.save(update_fields=["owner_whatsapp"])
    if monthly_price:
        from django.utils import timezone

        business.monthly_price = monthly_price
        business.billing_months = billing_months or 1
        business.plan_started_on = timezone.localdate()
        if monthly_price == PROMO_PRICE and not business.is_annual:
            business.price_after = REGULAR_PRICE
            business.price_change_on = add_months(timezone.localdate(), PROMO_MONTHS)
            business.billing_notes = f"Promo: {PROMO_MONTHS} meses a $40.000, luego $59.900"
        business.save(
            update_fields=[
                "monthly_price",
                "billing_months",
                "plan_started_on",
                "price_after",
                "price_change_on",
                "billing_notes",
            ]
        )
    if first_payment and monthly_price:
        note = "Primer año" if business.is_annual else "Primer mes"
        register_payment(
            business, amount=monthly_price, note=note, method=first_payment_method, by=by
        )
    url = password_setup_url(user)
    send_templated(
        f"Tu club {business.name} ya está listo",
        "client_welcome",
        {"user": user, "business": business, "url": url},
        [user.email],
    )
    if lead:
        Lead.objects.filter(pk=lead).update(status="cliente")
    return business, url
