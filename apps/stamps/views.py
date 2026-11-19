from django.shortcuts import render

from apps.businesses.permissions import business_required
from apps.programs.views import stamp_svgs


@business_required
def scanner(request):
    program = request.business.program
    svgs = stamp_svgs()
    return render(
        request,
        "stamps/scanner.html",
        {
            "program": program,
            "stamp_svg": svgs.get(program.stamp_icon, ""),
            "gift_svg": svgs["gift"],
        },
    )
