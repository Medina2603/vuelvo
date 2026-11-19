from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django_ratelimit.decorators import ratelimit

from apps.businesses.models import Business

from .forms import EnrollForm
from .models import Member
from .qr import qr_svg
from .services import enroll
from .tokens import card_token, check_card_token
from .wallet_links import wallet_links


def _business(slug):
    business = get_object_or_404(Business.objects.select_related("program"), slug=slug)
    if not business.is_active or not business.program.is_active:
        raise Http404
    return business


@ratelimit(key="ip", rate="10/h", method="POST", block=True)
def join(request, slug):
    """Public signup page: the QR on the poster points here."""
    business = _business(slug)
    program = business.program
    form = EnrollForm(request.POST or None)
    already = None
    if request.method == "POST":
        if form.is_bot:
            # Pretend success, store nothing.
            return render(request, "members/join_existing.html", {"business": business})
        if form.is_valid():
            source = "link" if request.GET.get("src") == "link" else "poster"
            member, created = enroll(
                program,
                name=form.cleaned_data["name"],
                email=form.cleaned_data["email"],
                phone=form.cleaned_data["phone"],
                marketing_opt_in=form.cleaned_data["marketing_opt_in"],
                source=source,
            )
            if created:
                url = reverse("members:done", args=[slug, member.serial_number])
                return redirect(f"{url}?t={card_token(member)}")
            already = member
    if already:
        return render(request, "members/join_existing.html", {"business": business})
    return render(
        request, "members/join.html", {"business": business, "program": program, "form": form}
    )


def _member_from_token(request, serial):
    member = get_object_or_404(
        Member.objects.select_related("business", "program"), serial_number=serial
    )
    if not check_card_token(member, request.GET.get("t", "")):
        raise Http404
    return member


def done(request, slug, serial):
    member = _member_from_token(request, serial)
    if member.business.slug != slug:
        raise Http404
    ctx = {"member": member, "business": member.business, "program": member.program}
    ctx.update(wallet_links(member))
    ctx["card_url"] = member.card_url(absolute=False)
    return render(request, "members/done.html", ctx)


def privacy(request, slug):
    business = _business(slug)
    return render(request, "members/privacy.html", {"business": business})


def _card_context(member):
    from apps.programs.views import stamp_svgs

    svgs = stamp_svgs()
    ctx = {
        "member": member,
        "business": member.business,
        "program": member.program,
        "token": card_token(member),
        "qr": qr_svg(member.qr_message),
        "svgs": svgs,
        "stamp_svg": svgs.get(member.program.stamp_icon, ""),
        "events": member.events.order_by("-created_at")[:5],
    }
    ctx.update(wallet_links(member))
    return ctx


@never_cache
def card(request, serial):
    """The web card (PWA). Refreshed by HTMX every 30 s."""
    member = _member_from_token(request, serial)
    ctx = _card_context(member)
    if request.htmx:
        return render(request, "members/_card_live.html", ctx)
    return render(request, "members/card.html", ctx)


def card_manifest(request, serial):
    member = _member_from_token(request, serial)
    p = member.program
    data = {
        "name": f"{p.name}",
        "short_name": member.business.name[:12],
        "start_url": member.card_url(absolute=False),
        "scope": "/c/",
        "display": "standalone",
        "background_color": p.background_color,
        "theme_color": p.background_color,
        "icons": [
            {
                "src": reverse("members:card_icon", args=[serial]) + f"?t={card_token(member)}",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "any maskable",
            }
        ],
    }
    return JsonResponse(data, content_type="application/manifest+json")


def card_icon(request, serial):
    from apps.programs.images import square_icon

    member = _member_from_token(request, serial)
    response = HttpResponse(square_icon(member.program, 512), content_type="image/png")
    response["Cache-Control"] = "public, max-age=86400"
    return response


def service_worker(request):
    js = """
const CACHE = 'selloclub-v1';
self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', (e) => e.waitUntil(self.clients.claim()));
self.addEventListener('fetch', (e) => {
  const req = e.request;
  if (req.method !== 'GET' || !new URL(req.url).pathname.startsWith('/c/')) return;
  e.respondWith(
    fetch(req).then((res) => {
      const copy = res.clone();
      caches.open(CACHE).then((c) => c.put(req, copy));
      return res;
    }).catch(() => caches.match(req))
  );
});
"""
    response = HttpResponse(js, content_type="application/javascript")
    response["Service-Worker-Allowed"] = "/c/"
    response["Cache-Control"] = "no-cache"
    return response
