import json
from functools import lru_cache
from pathlib import Path

from django.conf import settings
from django.contrib import messages
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET

from apps.businesses.permissions import owner_required
from apps.core.colors import HEX_RE

from .categories import PALETTE, STAMP_ICONS
from .forms import ProgramForm
from .images import render_strip
from .patterns import PATTERNS
from .services import save_program


@lru_cache(maxsize=1)
def stamp_svgs() -> dict[str, str]:
    base = Path(settings.BASE_DIR) / "static" / "stamps"
    names = [n for n, _ in STAMP_ICONS] + ["gift"]
    return {n: (base / f"{n}.svg").read_text() for n in names if (base / f"{n}.svg").exists()}


@owner_required
def editor(request):
    business = request.business
    program = business.program
    onboarding = request.GET.get("paso") == "2" or request.POST.get("paso") == "2"
    form = ProgramForm(request.POST or None, request.FILES or None, instance=program)
    if request.method == "POST" and form.is_valid():
        save_program(form, business)
        messages.success(
            request, "¡Tarjeta guardada! Las tarjetas de tus clientes se actualizarán."
        )
        if onboarding:
            return redirect("/app/publicar/?paso=3")
        return redirect("programs:editor")
    initial = {
        name: (form[name].value() if form[name].value() is not None else "")
        for name in ProgramForm.Meta.fields
    }
    initial["business_name"] = business.name
    initial["logo_url"] = business.logo.url if business.logo else ""
    ctx = {
        "form": form,
        "program": program,
        "onboarding": onboarding,
        "palette": PALETTE,
        "icons": STAMP_ICONS,
        "initial_json": json.loads(json.dumps(initial, default=str)),
        "svgs": stamp_svgs(),
    }
    return render(request, "programs/editor.html", ctx)


@owner_required
@require_GET
def preview_strip(request):
    """PNG of the stamp grid for the live preview (debounced from the editor)."""
    try:
        required = int(request.GET.get("n", 8))
        filled = int(request.GET.get("filled", 0))
    except ValueError:
        return HttpResponseBadRequest("Parámetros inválidos")
    icon = request.GET.get("icon", "star")
    bg = request.GET.get("bg", "#E2572B")
    fg = request.GET.get("fg", "#FFFFFF")
    pattern = request.GET.get("pattern", "none")
    if pattern not in PATTERNS:
        return HttpResponseBadRequest("Parámetros inválidos")
    if not (3 <= required <= 20) or icon not in dict(STAMP_ICONS):
        return HttpResponseBadRequest("Parámetros inválidos")
    if not (HEX_RE.match(bg) and HEX_RE.match(fg)):
        return HttpResponseBadRequest("Color inválido")
    png = render_strip(
        required=required,
        filled=max(0, min(filled, required)),
        icon=icon,
        background=bg.upper(),
        foreground=fg.upper(),
        scale=2,
        pattern=pattern,
    )
    response = HttpResponse(png, content_type="image/png")
    response["Cache-Control"] = "private, max-age=3600"
    return response


@owner_required
def publish(request):
    from apps.public.poster import SIZES, join_url

    business = request.business
    ctx = {
        "join_url": join_url(business),
        "sizes": SIZES,
        "onboarding": request.GET.get("paso") == "3",
        "program": business.program,
    }
    return render(request, "programs/publish.html", ctx)


@owner_required
def poster_download(request, size):
    from apps.public.poster import SIZES, poster_pdf

    if size not in SIZES:
        return HttpResponseBadRequest("Tamaño inválido")
    pdf = poster_pdf(request.business, size)
    response = HttpResponse(pdf, content_type="application/pdf")
    response["Content-Disposition"] = (
        f'attachment; filename="poster-{request.business.slug}-{size}.pdf"'
    )
    return response


@owner_required
def social_download(request):
    from apps.public.poster import social_png

    response = HttpResponse(social_png(request.business), content_type="image/png")
    response["Content-Disposition"] = f'attachment; filename="club-{request.business.slug}.png"'
    return response


@owner_required
def qr_download(request, fmt):
    from apps.members.qr import qr_svg
    from apps.public.poster import join_url, qr_sticker_png

    if fmt not in ("svg", "png"):
        return HttpResponseBadRequest("Formato inválido")
    url = join_url(request.business)
    if fmt == "svg":
        response = HttpResponse(qr_svg(url, border=2), content_type="image/svg+xml")
    else:
        response = HttpResponse(qr_sticker_png(request.business), content_type="image/png")
    response["Content-Disposition"] = f'attachment; filename="qr-{request.business.slug}.{fmt}"'
    return response
