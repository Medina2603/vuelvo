"""All stamp mutations live here. Each runs in a transaction with a row lock on the Member."""

from dataclasses import dataclass
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from apps.core.tasks_util import enqueue
from apps.members.models import Member

from .models import CardEvent


class StampError(Exception):
    """Base error with a user-facing Spanish message."""


class CooldownError(StampError):
    def __init__(self, minutes_ago: int, cooldown: int):
        self.minutes_ago = minutes_ago
        self.cooldown = cooldown
        when = "hace menos de 1 min" if minutes_ago < 1 else f"hace {minutes_ago} min"
        super().__init__(f"Ya recibió sello {when}.")


class NoRewardError(StampError):
    pass


class InactiveMemberError(StampError):
    pass


@dataclass
class StampResult:
    member: Member
    event: CardEvent
    reward_unlocked: bool = False


def _lock(member) -> Member:
    pk = member.pk if isinstance(member, Member) else member
    return Member.objects.select_for_update().select_related("program", "business").get(pk=pk)


def _sync_reward_flag(member: Member, now):
    if member.rewards_available > 0:
        if member.reward_available_at is None:
            member.reward_available_at = now
    else:
        member.reward_available_at = None


def _after_change(member: Member, reward_unlocked: bool = False):
    from .tasks import update_member_passes

    enqueue(update_member_passes, str(member.pk), notify_reward=reward_unlocked)


@transaction.atomic
def add_stamps(member, *, staff=None, count: int = 1, force: bool = False, now=None) -> StampResult:
    """Register a visit worth `count` stamps. `force` skips the cooldown (owner only)."""
    now = now or timezone.now()
    m = _lock(member)
    program = m.program
    if not m.is_active:
        raise InactiveMemberError("Esta tarjeta fue eliminada.")
    if count < 1:
        raise StampError("La cantidad de sellos debe ser al menos 1.")
    if count > 1 and not program.allow_multiple_stamps:
        raise StampError("Este club solo permite 1 sello por visita.")
    if count > program.max_stamps_per_visit and program.allow_multiple_stamps:
        raise StampError(f"Máximo {program.max_stamps_per_visit} sellos por visita.")
    if program.stamp_cooldown_minutes and m.last_visit_at and not force:
        elapsed = now - m.last_visit_at
        if elapsed < timedelta(minutes=program.stamp_cooldown_minutes):
            raise CooldownError(int(elapsed.total_seconds() // 60), program.stamp_cooldown_minutes)

    before = m.rewards_available
    if m.welcome_pending:
        CardEvent.objects.create(
            member=m,
            business=m.business,
            staff=staff,
            kind=CardEvent.WELCOME,
            stamps_delta=m.welcome_pending,
            note="Sellos de bienvenida (primera visita)",
            created_at=now,
        )
        m.current_stamps += m.welcome_pending
        m.total_stamps += m.welcome_pending
        m.welcome_pending = 0
    m.current_stamps += count
    m.total_stamps += count
    m.total_visits += 1
    m.first_visit_at = m.first_visit_at or now
    m.last_visit_at = now
    after = m.rewards_available
    if after > before:
        m.rewards_earned += after - before
    _sync_reward_flag(m, now)
    m.save()
    event = CardEvent.objects.create(
        member=m,
        business=m.business,
        staff=staff,
        kind=CardEvent.STAMP,
        stamps_delta=count,
        note="Sello forzado por el dueño" if force else "",
        created_at=now,
    )
    _after_change(m, reward_unlocked=after > before)
    return StampResult(m, event, reward_unlocked=after > before)


@transaction.atomic
def redeem_reward(member, *, staff=None, now=None) -> StampResult:
    now = now or timezone.now()
    m = _lock(member)
    if not m.is_active:
        raise InactiveMemberError("Esta tarjeta fue eliminada.")
    if m.rewards_available < 1:
        raise NoRewardError("Este cliente todavía no tiene premio disponible.")
    required = m.program.stamps_required
    m.current_stamps -= required
    m.rewards_redeemed += 1
    m.reward_available_at = None
    _sync_reward_flag(m, now)
    m.save()
    event = CardEvent.objects.create(
        member=m,
        business=m.business,
        staff=staff,
        kind=CardEvent.REDEEM,
        stamps_delta=-required,
        note=m.program.reward_title,
        created_at=now,
    )
    _after_change(m)
    return StampResult(m, event)


@transaction.atomic
def adjust_stamps(member, *, staff, delta: int, note: str, now=None) -> StampResult:
    """Manual correction by the owner. A reason is mandatory and stays in the audit log."""
    now = now or timezone.now()
    note = (note or "").strip()
    if not note:
        raise StampError("Escribe el motivo del ajuste.")
    if delta == 0:
        raise StampError("El ajuste no puede ser 0.")
    m = _lock(member)
    if m.current_stamps + delta < 0:
        raise StampError(f"El cliente solo tiene {m.current_stamps} sellos.")
    before = m.rewards_available
    m.current_stamps += delta
    if delta > 0:
        m.total_stamps += delta
    after = m.rewards_available
    if after > before:
        m.rewards_earned += after - before
    _sync_reward_flag(m, now)
    m.save()
    event = CardEvent.objects.create(
        member=m,
        business=m.business,
        staff=staff,
        kind=CardEvent.ADJUST,
        stamps_delta=delta,
        note=note[:200],
        created_at=now,
    )
    _after_change(m, reward_unlocked=after > before)
    return StampResult(m, event, reward_unlocked=after > before)


@transaction.atomic
def expire_member_reward(member, *, now=None) -> StampResult | None:
    now = now or timezone.now()
    m = _lock(member)
    days = m.program.reward_expiration_days
    if not days or not m.reward_available_at or m.rewards_available < 1:
        return None
    if m.reward_available_at + timedelta(days=days) > now:
        return None
    required = m.program.stamps_required
    m.current_stamps -= required
    m.reward_available_at = None
    _sync_reward_flag(m, now)
    m.save()
    event = CardEvent.objects.create(
        member=m,
        business=m.business,
        kind=CardEvent.EXPIRE,
        stamps_delta=-required,
        note="Premio vencido",
        created_at=now,
    )
    _after_change(m)
    return StampResult(m, event)


def expire_rewards(now=None) -> int:
    """Expire overdue rewards for every program that defines reward_expiration_days."""
    now = now or timezone.now()
    count = 0
    candidates = Member.objects.filter(
        is_active=True,
        reward_available_at__isnull=False,
        program__reward_expiration_days__isnull=False,
    ).values_list("pk", flat=True)
    for pk in candidates:
        if expire_member_reward(pk, now=now):
            count += 1
    return count


def refresh_program_passes(program):
    """Queue a refresh of the Google class and every member pass after a design change."""
    from .tasks import refresh_program

    enqueue(refresh_program, str(program.pk))
