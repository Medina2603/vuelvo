from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.programs.categories import defaults_for

from .models import Business, Membership, StaffInvite

RESERVED_SLUGS = {"app", "admin", "cuenta", "u", "c", "wallet", "static", "media", "api"}


def unique_slug(name: str) -> str:
    base = slugify(name)[:50] or "negocio"
    if base in RESERVED_SLUGS:
        base = f"{base}-club"
    slug, i = base, 2
    while Business.objects.filter(slug=slug).exists():
        slug = f"{base}-{i}"
        i += 1
    return slug


@transaction.atomic
def create_business(owner, *, name, category, **extra) -> Business:
    """Create a business, its owner membership and a program with category defaults."""
    from apps.programs.models import LoyaltyProgram

    business = Business.objects.create(
        owner=owner, name=name, slug=unique_slug(name), category=category, **extra
    )
    Membership.objects.create(user=owner, business=business, role=Membership.OWNER)
    d = defaults_for(category)
    program = LoyaltyProgram(
        business=business,
        name=f"Club {name}"[:60],
        stamps_required=d["goal"],
        reward_title=d["reward"] or "Un premio sorpresa",
        stamp_icon=d["icon"],
        background_color=d["color"],
    )
    program.apply_auto_colors()
    program.save()
    return business


def invite_staff(business, *, email, role, invited_by) -> StaffInvite:
    email = email.lower().strip()
    StaffInvite.objects.filter(business=business, email=email, accepted_at__isnull=True).delete()
    invite = StaffInvite.objects.create(
        business=business, email=email, role=role, invited_by=invited_by
    )
    from apps.accounts.emails import send_staff_invite

    send_staff_invite(invite)
    return invite


class InviteError(Exception):
    pass


@transaction.atomic
def accept_invite(invite: StaffInvite, user) -> Membership:
    if not invite.is_valid:
        raise InviteError("La invitación venció o ya fue usada.")
    if user.email.lower() != invite.email.lower():
        raise InviteError("Esta invitación es para otro correo.")
    membership, created = Membership.objects.get_or_create(
        user=user, business=invite.business, defaults={"role": invite.role}
    )
    invite.accepted_at = timezone.now()
    invite.save(update_fields=["accepted_at", "updated_at"])
    return membership


def remove_member_access(business, membership_id):
    membership = Membership.objects.get(id=membership_id, business=business)
    if membership.user_id == business.owner_id:
        raise InviteError("No puedes quitarle el acceso al dueño del negocio.")
    membership.delete()


# ---------------------------------------------------------------------------
# Payment reminders
# ---------------------------------------------------------------------------
REMINDER_DAYS_BEFORE = 5
OVERDUE_GRACE_DAYS = 5  # matches the terms: suspension may happen after 5 days


def _send_payment_reminder(business, kind: str, today) -> bool:
    from django.conf import settings
    from django.urls import reverse

    from apps.core.mail import send_templated

    from . import wompi

    price = wompi.effective_price(business)
    days = (business.paid_until - today).days
    if kind == "soon":
        subject = (
            f"Tu plan de {settings.APP_NAME} vence "
            f"{'mañana' if days == 1 else f'en {days} días'} · {business.name}"
        )
    else:
        subject = f"Tu plan de {settings.APP_NAME} está vencido · {business.name}"
    context = {
        "business": business,
        "owner": business.owner,
        "kind": kind,
        "days_left": days,
        "price": f"{price:,}".replace(",", "."),
        "suspend_on": business.paid_until + timezone.timedelta(days=OVERDUE_GRACE_DAYS),
        "plan_url": settings.SITE_URL + reverse("businesses:plan"),
        "online_payment": wompi.enabled(),
        "payment_instructions": settings.PAYMENT_INSTRUCTIONS,
        "whatsapp": settings.CONTACT_WHATSAPP,
    }
    return send_templated(subject, "payment_reminder", context, [business.owner.email])


def send_payment_reminders(today=None) -> dict:
    """Email owners whose plan ends within 5 days, or ended up to 5 days ago.

    Safe to run many times a day: each (business, kind, period) is sent once.
    """
    from django.db import IntegrityError

    from .models import PaymentReminder

    today = today or timezone.localdate()
    sent = {"soon": 0, "overdue": 0}
    qs = Business.objects.select_related("owner").filter(
        is_active=True,
        monthly_price__gt=0,
        paid_until__isnull=False,
        paid_until__gte=today - timezone.timedelta(days=OVERDUE_GRACE_DAYS),
        paid_until__lte=today + timezone.timedelta(days=REMINDER_DAYS_BEFORE),
    )
    for business in qs:
        if not business.owner or not business.owner.email:
            continue
        kind = PaymentReminder.OVERDUE if business.paid_until < today else PaymentReminder.SOON
        if business.paid_until == today:
            continue  # the "soon" email already went out; the overdue one goes tomorrow
        try:
            with transaction.atomic():
                PaymentReminder.objects.create(
                    business=business, kind=kind, period_end=business.paid_until
                )
        except IntegrityError:
            continue  # already reminded for this period
        if _send_payment_reminder(business, kind, today):
            sent[kind] += 1
        else:  # let the next run retry
            PaymentReminder.objects.filter(
                business=business, kind=kind, period_end=business.paid_until
            ).delete()
    return sent
