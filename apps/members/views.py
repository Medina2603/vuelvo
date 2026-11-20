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


DEVICE_SALT = "vuelvo.device"
DEVICE_MAX_AGE = 60 * 60 * 24 * 730  # 2 years


def _device_cookie_name(business) -> str:
    return f"vc_{business.slug}"[:60]


def remember_device(response, member):
    """Remember on this phone which card it holds, so re-scanning the QR opens it."""
    response.set_signed_cookie(
        _device_cookie_name(member.business),
        str(member.serial_number),
        salt=DEVICE_SALT,
        max_age=DEVICE_MAX_AGE,
        httponly=True,
        samesite="Lax",
        secure=request_is_secure(response),
    )
    return response


def request_is_secure(response) -> bool:
    from django.conf import settings

    return settings.SITE_URL.startswith("https://")


def device_member(request, business):
    serial = request.get_signed_cookie(
        _device_cookie_name(business), default=None, salt=DEVICE_SALT, max_age=DEVICE_MAX_AGE
    )
    if not serial:
        return None
    return (
        Member.objects.select_related("business", "program")
        .filter(serial_number=serial, business=business, is_active=True)
        .first()
    )


@ratelimit(key="ip", rate="10/h", method="POST", block=True)
def join(request, slug):
    """Public signup page: the QR on the poster points here."""
    business = _business(slug)
    program = business.program
    if request.method == "GET" and request.GET.get("otra") != "1":
        mine = device_member(request, business)
        if mine:  # already a member on this phone: straight to the card
            return redirect(mine.card_url(absolute=False))
    enter_error = request.session.pop("enter_error", "")
    enter_phone = request.session.pop("enter_phone", "")
    form = EnrollForm(request.POST or None, initial={"phone": enter_phone} if enter_phone else None)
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
                return remember_device(redirect(f"{url}?t={card_token(member)}"), member)
            if member and member.is_active:  # already in the club: open their card
                return remember_device(redirect(member.card_url(absolute=False)), member)
            already = member
    if already:
        return render(request, "members/join_existing.html", {"business": business})
    ctx = {
        "business": business,
        "program": program,
        "form": form,
        "enter_error": enter_error,
        "enter_phone": enter_phone,
    }
    return render(request, "members/join.html", ctx)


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
    return remember_device(render(request, "members/done.html", ctx), member)


def privacy(request, slug):
    business = _business(slug)
    return render(request, "public/privacy.html", {"business": business})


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
    return remember_device(render(request, "members/card.html", ctx), member)


@ratelimit(key="ip", rate="10/h", method="POST", block=True)
def enter(request, slug):
    """'Ya soy del club': open the card by phone number (POST → redirect, errors via session)."""
    from .services import find_member

    business = _business(slug)
    if request.method != "POST":
        return redirect("members:join", slug=slug)
    phone = (request.POST.get("celular") or "").strip()[:30]
    digits = "".join(ch for ch in phone if ch.isdigit())
    error = ""
    if not digits:
        error = "Escribe tu número de celular."
    elif not 7 <= len(digits) <= 15:
        error = "Ese número no parece válido. Revísalo, por ejemplo 300 123 4567."
    else:
        member = find_member(business.program, phone=phone)
        if member and member.is_active:
            return remember_device(redirect(member.card_url(absolute=False)), member)
        error = "No encontramos ese celular en el club. ¿Primera vez? Inscríbete abajo, es gratis."
    request.session["enter_error"] = error
    request.session["enter_phone"] = phone
    return redirect(reverse("members:join", args=[slug]) + "?otra=1#entrar")


@ratelimit(key="ip", rate="5/h", method="POST", block=True)
def recover(request, slug):
    """Lost card: send the card link to the email on file. Never reveals if someone exists."""
    from .services import find_member, send_card_email_async

    business = _business(slug)
    sent = False
    if request.method == "POST":
        value = (request.POST.get("contacto") or "").strip()
        if value:
            member = find_member(
                business.program,
                email=value if "@" in value else "",
                phone="" if "@" in value else value,
            )
            if member and member.is_active:
                send_card_email_async(member)
        sent = True
    return render(
        request,
        "members/recover.html",
        {"business": business, "program": business.program, "sent": sent},
    )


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
