from django.shortcuts import redirect, render

from apps.businesses.permissions import business_required

from . import queries


def home(request):
    # Platform admins without a business of their own land on their separate panel.
    if request.user.is_authenticated and request.user.is_staff and not request.business:
        return redirect("platform:home")
    return _business_home(request)


@business_required
def _business_home(request):
    if not request.membership.is_owner:
        return redirect("stamps:scanner")
    business = request.business
    try:
        days = int(request.GET.get("periodo", 30))
    except ValueError:
        days = 30
    if days not in queries.PERIODS:
        days = 30
    current, _ = queries.windows(days)
    data = queries.summary(business, days)
    grid = queries.heatmap(business, current)
    ctx = {
        "days": days,
        "periods": queries.PERIODS,
        "s": data["current"],
        "d": data["delta"],
        "weekly": queries.weekly_visits(business),
        "heatmap": grid,
        "heat_max": max((max(row) for row in grid), default=0),
        "weekdays": queries.WEEKDAYS,
        "top": queries.top_members(business, current),
        "risk": queries.at_risk(business),
        "unclaimed": queries.unclaimed_rewards(business),
        "has_members": business.members.exists(),
    }
    return render(request, "analytics/dashboard.html", ctx)
