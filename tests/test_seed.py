from django.core.management import call_command

from apps.analytics import queries
from apps.businesses.models import Business


def test_seed_demo_fills_dashboard(db):
    call_command("seed_demo", members=60, verbosity=0)
    business = Business.objects.get(slug="panaderia-sol")
    assert business.members.count() >= 55
    current, _ = queries.windows(30)
    stats = queries.period_stats(business, current)
    assert stats["visits"] > 0 and stats["coming"] > 0
    assert sum(w["first"] + w["returning"] for w in queries.weekly_visits(business)) > 0
    # Re-running replaces the demo instead of duplicating it
    call_command("seed_demo", members=10, verbosity=0)
    assert Business.objects.filter(name="Panadería Sol").count() == 1
