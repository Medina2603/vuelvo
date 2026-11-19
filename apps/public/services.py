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
    start = business.paid_until if business.paid_until and business.paid_until > today else today
    period_end = add_months(start, months)
    payment = Payment.objects.create(
        business=business, amount=amount, period_end=period_end, note=note, registered_by=by
    )
    business.paid_until = period_end
    business.is_active = True
    business.save(update_fields=["paid_until", "is_active", "updated_at"])
    return payment


def platform_stats() -> dict:
    from datetime import timedelta

    from django.db.models import Sum
    from django.utils import timezone

    from apps.businesses.models import Business
    from apps.members.models import Member
    from apps.stamps.models import CardEvent

    active = Business.objects.filter(is_active=True)
    today = timezone.localdate()
    return {
        "businesses": active.count(),
        "members": Member.objects.filter(is_active=True, business__is_active=True).count(),
        "stamps_30d": CardEvent.objects.filter(
            kind="stamp", created_at__gte=timezone.now() - timedelta(days=30)
        ).count(),
        "mrr": active.aggregate(s=Sum("monthly_price"))["s"] or 0,
        "overdue": active.filter(paid_until__lt=today).count(),
        "leads": Lead.objects.filter(status="nuevo").count(),
    }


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
        business.monthly_price = monthly_price
        business.save(update_fields=["monthly_price"])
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
