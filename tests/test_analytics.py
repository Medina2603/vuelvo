from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.analytics import queries
from apps.stamps.models import CardEvent

from .factories import MemberFactory

BOG = ZoneInfo("America/Bogota")
NOW = datetime(2026, 11, 18, 15, 0, tzinfo=BOG)  # Wednesday


def visit(member, when):
    CardEvent.objects.create(
        member=member, business=member.business, kind="stamp", stamps_delta=1, created_at=when
    )
    member.first_visit_at = member.first_visit_at or when
    member.last_visit_at = max(filter(None, [member.last_visit_at, when]))
    member.total_visits += 1
    member.save()


@pytest.fixture
def data(business, other_business):
    a = MemberFactory(business=business)
    b = MemberFactory(business=business)
    c = MemberFactory(business=business)
    noise = MemberFactory(business=other_business)
    for days in (40, 10, 3):
        visit(a, NOW - timedelta(days=days))
    visit(b, NOW - timedelta(days=5))
    visit(c, NOW - timedelta(days=45))
    for _ in range(5):
        visit(noise, NOW - timedelta(days=1))
    CardEvent.objects.create(
        member=a,
        business=business,
        kind="redeem",
        stamps_delta=-8,
        created_at=NOW - timedelta(days=2),
    )
    return a, b, c


def test_period_stats(business, data):
    current, previous = queries.windows(30, NOW)
    s = queries.period_stats(business, current)
    assert s["coming"] == 2  # a and b (c came 45 days ago)
    assert s["visits"] == 3
    assert s["visits_per_member"] == 1.5
    assert s["returning_pct"] == 50  # a came twice of 2 active
    assert s["redeemed"] == 1
    p = queries.period_stats(business, previous)
    assert p["coming"] == 2 and p["visits"] == 2


def test_summary_delta(business, data):
    out = queries.summary(business, 30, NOW)
    assert out["delta"]["visits"] == {"pct": 50, "direction": "up"}
    assert out["delta"]["redeemed"]["pct"] == 100


def test_new_members_counts_creation(business, data):
    current, _ = queries.windows(30, timezone.now())
    assert queries.period_stats(business, current)["new_members"] == 3


def test_heatmap_uses_business_timezone(business):
    m = MemberFactory(business=business)
    # 23:30 Bogotá on Monday = 04:30 UTC Tuesday
    when = datetime(2026, 11, 16, 23, 30, tzinfo=BOG)
    visit(m, when)
    current, _ = queries.windows(30, NOW)
    grid = queries.heatmap(business, current)
    assert grid[0][23] == 1  # Monday, 23h local
    assert sum(map(sum, grid)) == 1


def test_heatmap_respects_other_timezone(business):
    business.timezone = "Europe/Madrid"
    business.save()
    m = MemberFactory(business=business)
    visit(m, datetime(2026, 11, 16, 23, 30, tzinfo=BOG))  # 05:30 Tuesday in Madrid
    current, _ = queries.windows(30, NOW)
    assert queries.heatmap(business, current)[1][5] == 1


def test_weekly_first_vs_return(business, data):
    weeks = queries.weekly_visits(business, now=NOW)
    assert len(weeks) == 12
    total_first = sum(w["first"] for w in weeks)
    total_return = sum(w["returning"] for w in weeks)
    assert total_first == 3  # first visits of a, b, c
    assert total_return == 2  # a's 2nd and 3rd visits
    assert weeks[-1]["week"] == "2026-11-16"


def test_weekly_groups_by_local_week(business):
    m = MemberFactory(business=business)
    # Sunday 22:00 Bogotá = Monday 03:00 UTC: must count in the week of Nov 9, not Nov 16
    visit(m, datetime(2026, 11, 15, 22, 0, tzinfo=BOG))
    weeks = {w["week"]: w for w in queries.weekly_visits(business, now=NOW)}
    assert weeks["2026-11-09"]["first"] == 1
    assert weeks["2026-11-16"]["first"] == 0


def test_lists(business, data):
    a, b, c = data
    current, _ = queries.windows(30, NOW)
    assert list(queries.top_members(business, current))[0] == a
    c.total_visits = 3
    c.save()
    assert list(queries.at_risk(business, now=NOW)) == [c]
    b.current_stamps = 8
    b.save()
    assert list(queries.unclaimed_rewards(business)) == [b]


def test_dashboard_renders(owner_client, data):
    response = owner_client.get(reverse("dashboard:home") + "?periodo=90")
    assert response.status_code == 200
    assert response.context["days"] == 90
    assert "Visitas por semana" in response.content.decode()


def test_dashboard_bad_period_defaults(owner_client):
    assert owner_client.get(reverse("dashboard:home") + "?periodo=abc").context["days"] == 30
