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
