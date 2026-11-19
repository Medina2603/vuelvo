from django.shortcuts import redirect, render

from apps.businesses.permissions import business_required


@business_required
def home(request):
    if not request.membership.is_owner:
        return redirect("stamps:scanner")
    return render(request, "analytics/dashboard.html", {})
