from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core.tasks_util import enqueue
from apps.stamps.models import CardEvent

from .models import Member


def find_member(program, email):
    return Member.objects.filter(program=program, email__iexact=email.strip()).first()


def enroll(
    program,
    *,
    name: str,
    email: str,
    phone: str = "",
    marketing_opt_in: bool = False,
    source: str = "poster",
    staff=None,
    send_email: bool = True,
) -> tuple[Member, bool]:
    """Create a member (with consent timestamp and welcome stamps) or return the existing one.

    Returns (member, created). Existing members get their card link re-sent by email.
    """
    email = email.strip().lower()
    existing = find_member(program, email)
    if existing:
        if send_email and existing.is_active:
            send_card_email_async(existing)
        return existing, False
    now = timezone.now()
    try:
        with transaction.atomic():
            member = Member.objects.create(
                business=program.business,
                program=program,
                name=name.strip()[:80],
                email=email,
                phone=phone.strip()[:30],
                consent_at=now,
                marketing_opt_in=marketing_opt_in,
                source=source,
                current_stamps=program.welcome_stamps,
                total_stamps=program.welcome_stamps,
            )
            if program.welcome_stamps:
                CardEvent.objects.create(
                    member=member,
                    business=program.business,
                    staff=staff,
                    kind=CardEvent.WELCOME,
                    stamps_delta=program.welcome_stamps,
                    note="Sellos de bienvenida",
                    created_at=now,
                )
    except IntegrityError:
        # Concurrent signup with the same email: return the winner.
        return find_member(program, email), False
    if send_email:
        send_card_email_async(member)
    return member, True


def send_card_email_async(member):
    from .tasks import send_card_email

    enqueue(send_card_email, str(member.pk))


@transaction.atomic
def delete_member(member, *, staff=None):
    """Data-deletion request (Ley 1581): anonymize the member and revoke their passes."""
    m = Member.objects.select_for_update().get(pk=member.pk)
    m.name = "Cliente eliminado"
    m.email = f"eliminado-{m.serial_number.hex}@invalid.selloclub"
    m.phone = ""
    m.marketing_opt_in = False
    m.is_active = False
    m.save()
    m.events.update(note="")
    from apps.stamps.tasks import update_member_passes

    enqueue(update_member_passes, str(m.pk))
    return m
