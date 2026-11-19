"""Dashboard metrics (SPEC §8). Aggregates in the database, in the business's timezone."""

from dataclasses import dataclass
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.db.models import Case, Count, F, IntegerField, Q, Sum, Value, When
from django.db.models.functions import ExtractHour, ExtractIsoWeekDay, TruncWeek
from django.utils import timezone

from apps.members.models import Member
from apps.stamps.models import CardEvent

PERIODS = {30: "30 días", 90: "90 días", 365: "1 año"}
WEEKDAYS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


@dataclass
class Window:
    start: object
    end: object


def windows(days: int, now=None) -> tuple[Window, Window]:
    now = now or timezone.now()
    current = Window(now - timedelta(days=days), now)
    previous = Window(current.start - timedelta(days=days), current.start)
    return current, previous


def _events(business, window: Window, kind: str):
    return CardEvent.objects.filter(
        business=business, kind=kind, created_at__gte=window.start, created_at__lt=window.end
    )


def period_stats(business, window: Window) -> dict:
    stamps = _events(business, window, CardEvent.STAMP)
    per_member = stamps.values("member").annotate(n=Count("id"))
    coming = per_member.count()
    returning = per_member.filter(n__gte=2).count()
    visits = stamps.count()
    members_total = Member.objects.filter(
        business=business, is_active=True, created_at__lt=window.end
    ).count()
    return {
        "coming": coming,
        "members_total": members_total,
        "visits": visits,
        "visits_per_member": round(visits / coming, 1) if coming else 0,
        "new_members": Member.objects.filter(
            business=business, created_at__gte=window.start, created_at__lt=window.end
        ).count(),
        "returning_pct": round(100 * returning / coming) if coming else 0,
        "redeemed": _events(business, window, CardEvent.REDEEM).count(),
    }


def _delta(current: float, previous: float) -> dict:
    if previous == 0:
        pct = None if current == 0 else 100
    else:
        pct = round(100 * (current - previous) / previous)
    direction = "flat" if not pct else ("up" if pct > 0 else "down")
    return {"pct": pct, "direction": direction}


def summary(business, days: int = 30, now=None) -> dict:
    current, previous = windows(days, now)
    cur = period_stats(business, current)
    prev = period_stats(business, previous)
    keys = ["coming", "visits", "new_members", "returning_pct", "redeemed"]
    return {
        "current": cur,
        "previous": prev,
        "delta": {k: _delta(cur[k], prev[k]) for k in keys},
    }


def weekly_visits(business, weeks: int = 12, now=None) -> list[dict]:
    """Stamp events per local week, split into first visits and returns."""
    now = now or timezone.now()
    tz = ZoneInfo(business.timezone)
    local_now = now.astimezone(tz)
    this_monday = (local_now - timedelta(days=local_now.weekday())).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    start = this_monday - timedelta(weeks=weeks - 1)
    rows = (
        CardEvent.objects.filter(business=business, kind=CardEvent.STAMP, created_at__gte=start)
        .annotate(
            week=TruncWeek("created_at", tzinfo=tz),
            is_first=Case(
                When(created_at=F("member__first_visit_at"), then=Value(1)),
                default=Value(0),
                output_field=IntegerField(),
            ),
        )
        .values("week")
        .annotate(total=Count("id"), first=Sum("is_first"))
        .order_by("week")
    )
    by_week = {r["week"].date(): r for r in rows}
    out = []
    for i in range(weeks):
        monday = (start + timedelta(weeks=i)).date()
        row = by_week.get(monday, {"total": 0, "first": 0})
        first = row["first"] or 0
        out.append(
            {
                "week": monday.isoformat(),
                "label": monday.strftime("%d/%m"),
                "first": first,
                "returning": row["total"] - first,
            }
        )
    return out


def heatmap(business, window: Window) -> list[list[int]]:
    """7×24 matrix (Mon..Sun × 0..23 h) of visits in the business's timezone."""
    tz = ZoneInfo(business.timezone)
    rows = (
        _events(business, window, CardEvent.STAMP)
        .annotate(
            dow=ExtractIsoWeekDay("created_at", tzinfo=tz),
            hour=ExtractHour("created_at", tzinfo=tz),
        )
        .values("dow", "hour")
        .annotate(n=Count("id"))
    )
    grid = [[0] * 24 for _ in range(7)]
    for r in rows:
        grid[r["dow"] - 1][r["hour"]] = r["n"]
    return grid


def top_members(business, window: Window, limit: int = 8):
    return (
        Member.objects.filter(business=business, is_active=True)
        .annotate(
            period_visits=Count(
                "events",
                filter=Q(
                    events__kind=CardEvent.STAMP,
                    events__created_at__gte=window.start,
                    events__created_at__lt=window.end,
                ),
            )
        )
        .filter(period_visits__gt=0)
        .order_by("-period_visits", "-last_visit_at")[:limit]
    )


def at_risk(business, now=None, limit: int = 8):
    now = now or timezone.now()
    return Member.objects.filter(
        business=business,
        is_active=True,
        total_visits__gte=3,
        last_visit_at__lt=now - timedelta(days=30),
    ).order_by("-total_visits", "last_visit_at")[:limit]


def unclaimed_rewards(business, limit: int = 8):
    return (
        Member.objects.filter(
            business=business, is_active=True, current_stamps__gte=F("program__stamps_required")
        )
        .select_related("program")
        .order_by("reward_available_at")[:limit]
    )
