from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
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
    token = default_token_generator.make_token(user)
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
def register_payment(business, *, amount: int, months: int = 1, note: str = "", by=None):
    from django.utils import timezone

    from apps.businesses.models import Payment

    today = timezone.localdate()
    apply_scheduled_price(business, today)
    start = business.paid_until if business.paid_until and business.paid_until > today else today
    period_end = add_months(start, months)
    payment = Payment.objects.create(
        business=business, amount=amount, period_end=period_end, note=note, registered_by=by
    )
    business.paid_until = period_end
    business.is_active = True
    business.save(
        update_fields=[
            "paid_until",
            "is_active",
            "monthly_price",
            "price_after",
            "price_change_on",
            "updated_at",
        ]
    )
    return payment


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
        "mrr": active.aggregate(s=Sum("monthly_price"))["s"] or 0,
        "overdue": active.filter(paid_until__lt=today).count(),
        "due_soon": active.filter(
            paid_until__gte=today, paid_until__lte=today + timedelta(days=5)
        ).count(),
        "collected_month": Payment.objects.filter(created_at__date__gte=month_start).aggregate(
            s=Sum("amount")
        )["s"]
        or 0,
        "leads": Lead.objects.filter(status="nuevo").count(),
    }


def reminder_whatsapp_url(business) -> str:
    """WhatsApp link to remind the owner about the monthly payment (uses the business phone)."""
    from urllib.parse import quote

    digits = "".join(ch for ch in business.phone if ch.isdigit())
    if len(digits) == 10 and digits.startswith("3"):
        digits = "57" + digits
    if len(digits) < 10:
        return ""
    when = business.paid_until.strftime("%d/%m/%Y") if business.paid_until else ""
    verb = "venció" if business.billing_status == "vencido" else "vence"
    text = (
        f"Hola {business.owner.first_name}! Te recordamos que la mensualidad de "
        f"{settings.APP_NAME} para {business.name} {verb} el {when}. "
        f"Puedes ver cómo pagar en {settings.SITE_URL}/app/plan/"
    )
    return f"https://wa.me/{digits}?text={quote(text)}"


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
    monthly_price=0,
    first_payment=False,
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
    if monthly_price:
        from django.utils import timezone

        business.monthly_price = monthly_price
        if monthly_price == PROMO_PRICE:
            business.price_after = REGULAR_PRICE
            business.price_change_on = add_months(timezone.localdate(), PROMO_MONTHS)
            business.billing_notes = f"Promo: {PROMO_MONTHS} meses a $40.000, luego $59.900"
        business.save(
            update_fields=["monthly_price", "price_after", "price_change_on", "billing_notes"]
        )
    if first_payment and monthly_price:
        register_payment(business, amount=monthly_price, months=1, note="Primer mes", by=by)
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
