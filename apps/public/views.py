from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django_ratelimit.decorators import ratelimit

EXAMPLES = [
    {
        "emoji": "☕",
        "ph": "coffee",
        "name": "Cafetería",
        "goal": 8,
        "reward": "Un café gratis",
        "color": "#6B3E26",
    },
    {
        "emoji": "🥐",
        "ph": "bread",
        "name": "Panadería",
        "goal": 8,
        "reward": "Un pan dulce",
        "color": "#C8792B",
    },
    {
        "emoji": "💈",
        "ph": "scissors",
        "name": "Barbería",
        "goal": 6,
        "reward": "Un corte gratis",
        "color": "#1F2A44",
    },
    {
        "emoji": "🍦",
        "ph": "ice-cream",
        "name": "Heladería",
        "goal": 8,
        "reward": "Un helado",
        "color": "#E86A92",
    },
    {
        "emoji": "🚗",
        "ph": "car",
        "name": "Lavadero",
        "goal": 6,
        "reward": "Un lavado",
        "color": "#1C6DD0",
    },
    {
        "emoji": "🏋️",
        "ph": "barbell",
        "name": "Gimnasio",
        "goal": 10,
        "reward": "Una clase",
        "color": "#2E7D5B",
    },
]


STEPS = [
    {
        "title": "Diseña tu tarjeta",
        "text": "Elige el ícono del sello, tus colores, cuántos sellos hacen falta y qué se gana. "
        "Lo ves en vivo tal como saldrá en Apple Wallet, Google Wallet y la web.",
        "bullets": [
            "16 íconos: café, pan, tijeras, pesa…",
            "De 3 a 20 sellos",
            "Tu logo y tus colores",
        ],
        "img": "img/screens/editor.webp",
        "kind": "browser",
        "path": "/app/tarjeta",
    },
    {
        "title": "Imprime el póster",
        "text": "Descargas un póster con el QR de tu club en tamaño carta, media carta o "
        "tarjeta doblable para la mesa. También una imagen para Instagram y WhatsApp.",
        "bullets": ["Listo para imprimir", "Enlace para tu bio y estados", "Con tus colores"],
        "img": "img/screens/poster.webp",
        "kind": "paper",
    },
    {
        "title": "Tu cliente se inscribe en 20 segundos",
        "text": "Escanea con la cámara, escribe su nombre y correo, y guarda la tarjeta en su Wallet. "
        "Sin descargar apps ni crear contraseñas.",
        "bullets": [
            "Autorización de datos (Ley 1581)",
            "Le llega la tarjeta al correo",
            "Una sola tarjeta por persona",
        ],
        "img": "img/screens/join.webp",
        "kind": "phone",
    },
    {
        "title": "Sumas sellos con tu celular",
        "text": "Tú o tu cajero escanean el QR del cliente y tocan “+1 sello”. Cuando completa la "
        "tarjeta, la app te avisa y canjeas el premio con un toque.",
        "bullets": ["Evita sellos dobles", "Búsqueda por nombre o celular", "Varios cajeros"],
        "img": "img/screens/scanner.webp",
        "kind": "phone",
    },
    {
        "title": "Miras quién vuelve",
        "text": "Cuántos clientes vienen, cuántos regresan, a qué horas se llena el local y quién "
        "dejó de venir para que lo invites otra vez.",
        "bullets": ["Comparación con el mes anterior", "Mapa de horas pico", "Exporta a Excel"],
        "img": "img/screens/dashboard.webp",
        "kind": "browser",
        "path": "/app",
    },
]

PLANS = [
    {
        "key": "mensual",
        "name": "Mensual",
        "price": "59.900",
        "period": "/mes",
        "tag": "Sin permanencia",
        "desc": "Todo para que tus clientes vuelvan.",
        "features": [
            "Tarjeta web y Google Wallet",
            "Póster con QR e imagen para redes",
            "Escáner para tu equipo",
            "Métricas de visitas y regreso",
            "Soporte por WhatsApp",
        ],
        "highlight": True,
    },
    {
        "key": "anual",
        "name": "Anual",
        "price": "599.000",
        "period": "/año",
        "tag": "2 meses gratis",
        "desc": "Paga una vez y olvídate todo el año.",
        "features": [
            "Todo lo del plan Mensual",
            "Equivale a $49.900 al mes",
            "Prioridad en nuevas funciones",
        ],
    },
]

PROMO = {
    "price": "40.000",
    "months": 2,
    "label": "noviembre",
}


def promo_active() -> bool:
    from django.conf import settings
    from django.utils import timezone

    return bool(settings.PROMO_END) and timezone.localdate() <= settings.PROMO_END


def promo_days_left() -> int:
    from django.conf import settings
    from django.utils import timezone

    return (settings.PROMO_END - timezone.localdate()).days + 1 if promo_active() else 0


FEATURES = [
    {
        "icon": "bell-ringing",
        "title": "Avisos solos",
        "text": "“Te falta 1 sello” en la pantalla de bloqueo.",
    },
    {"icon": "users-three", "title": "Tu equipo", "text": "Invita cajeros; no ven tus números."},
    {
        "icon": "gift",
        "title": "Premios claros",
        "text": "Canje con confirmación y sobrantes guardados.",
    },
    {
        "icon": "shield-check",
        "title": "Tus datos, tuyos",
        "text": "Cada negocio con su base de clientes aparte.",
    },
]

FAQS = [
    {
        "q": "¿Mis clientes tienen que descargar una app?",
        "a": "No. La tarjeta se guarda en Apple Wallet o Google Wallet, que ya vienen en el celular, o "
        "se abre en el navegador. Solo escanean el QR y escriben nombre y correo.",
    },
    {
        "q": "¿Y si un cliente no tiene iPhone ni Android moderno?",
        "a": "Siempre puede usar la tarjeta web: funciona en cualquier celular con navegador y se puede "
        "agregar a la pantalla de inicio como si fuera una app.",
    },
    {
        "q": "¿Puedo cambiar el premio o la cantidad de sellos después?",
        "a": "Sí, cuando quieras. Nadie pierde los sellos que ya tiene y las tarjetas se actualizan solas.",
    },
    {
        "q": "¿Qué pasa si alguien intenta hacer trampa?",
        "a": "Cada QR es único, solo tu equipo puede sumar sellos y hay un tiempo mínimo entre sellos del "
        "mismo cliente para evitar sellos dobles.",
    },
    {
        "q": "¿Mis clientes se mezclan con los de otros negocios?",
        "a": "Nunca. Cada negocio tiene su propia base de clientes, sus métricas y su equipo, separados.",
    },
    {
        "q": "¿Cuánto cuesta?",
        "a": "$59.900 al mes sin permanencia, o $599.000 al año (2 meses gratis). Antes de decidir te visitamos o hacemos una videollamada gratis.",
    },
    {
        "q": "¿Cómo empiezo?",
        "a": "Agenda una demo. Vamos a tu local o hacemos una videollamada, diseñamos tu tarjeta y te "
        "entregamos el acceso con tu usuario y contraseña.",
    },
]


def _referrer_name(request) -> str:
    """Business whose customer card brought this visitor (?ref=<slug>), kept in the session."""
    from apps.businesses.models import Business

    slug = request.GET.get("ref", "").strip()
    if slug:
        b = Business.objects.filter(slug=slug).only("name").first()
        if b:
            request.session["ref_business"] = b.name
    return request.session.get("ref_business", "")


# While the wallets are hidden (WALLETS_VISIBLE=False) the landing copy must not promise them.
NO_WALLET_COPY = {
    "Lo ves en vivo tal como saldrá en Apple Wallet, Google Wallet y la web.": (
        "Lo ves en vivo tal como la verán tus clientes en su celular."
    ),
    "y guarda la tarjeta en su Wallet. ": "y su tarjeta queda guardada en el celular. ",
    "Tarjeta web y Google Wallet": "Tarjeta digital en el celular",
    "No. La tarjeta se guarda en Apple Wallet o Google Wallet, que ya vienen en el celular, o "
    "se abre en el navegador.": "No. La tarjeta se abre en el navegador del celular y queda guardada ahí.",
}


def _hide_wallets(value):
    from django.conf import settings

    if settings.WALLETS_VISIBLE:
        return value
    if isinstance(value, str):
        for old, new in NO_WALLET_COPY.items():
            value = value.replace(old, new)
        return value
    if isinstance(value, list):
        return [_hide_wallets(v) for v in value]
    if isinstance(value, dict):
        return {k: _hide_wallets(v) for k, v in value.items()}
    return value


def landing(request, form=None):
    from apps.programs.views import stamp_svgs

    from .forms import LeadForm

    svgs = stamp_svgs()
    ctx = {
        "examples": EXAMPLES,
        "steps": _hide_wallets(STEPS),
        "features": _hide_wallets([f | {"delay": i * 0.08} for i, f in enumerate(FEATURES)]),
        "faqs": _hide_wallets(FAQS),
        "lead_form": form or LeadForm(initial={"referred_from": _referrer_name(request)}),
        "plans": _hide_wallets(PLANS),
        "promo": PROMO if promo_active() else None,
        "promo_days": promo_days_left(),
        "svgs": {"bread": svgs["bread"], "gift": svgs["gift"]},
    }
    return render(request, "public/landing.html", ctx)


@ratelimit(key="ip", rate="8/h", method="POST", block=True)
def demo_request(request):
    from .forms import LeadForm
    from .services import notify_new_lead

    if request.method != "POST":
        return redirect("/#demo")
    form = LeadForm(request.POST)
    if form.data.get("website"):
        return render(request, "public/demo_thanks.html", {"lead": None})
    if not form.is_valid():
        return landing(request, form)
    lead = form.save()
    notify_new_lead(lead)
    return render(request, "public/demo_thanks.html", {"lead": lead})


def privacy(request):
    return render(request, "public/privacy.html")


def terms(request):
    return render(request, "public/terms.html")


def health(request):
    return JsonResponse({"ok": True})


def csrf_failure(request, reason=""):
    """Expired/mismatched form token (old tab, back button, two tabs). Recover instead of a 403."""
    from django.contrib import messages
    from django.urls import reverse

    login_url = reverse("accounts:login")
    if request.path.startswith(login_url):
        if request.user.is_authenticated:
            return redirect("dashboard:home")
        messages.info(request, "Tu sesión se renovó. Escribe de nuevo tu correo y contraseña.")
        from urllib.parse import quote

        next_url = request.POST.get("next") or request.GET.get("next") or ""
        return redirect(f"{login_url}?next={quote(next_url)}" if next_url else login_url)
    return render(request, "errors/csrf.html", status=403)


def ratelimited(request, exception=None):
    return render(request, "errors/429.html", status=429)


def error_404(request, exception=None):
    return render(request, "errors/404.html", status=404)


def error_403(request, exception=None):
    return render(request, "errors/403.html", {"message": str(exception or "")}, status=403)


def error_500(request):
    try:
        return render(request, "errors/500.html", status=500)
    except Exception:
        return HttpResponse("Algo salió mal. Intenta de nuevo en un momento.", status=500)
