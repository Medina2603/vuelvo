from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django_ratelimit.decorators import ratelimit

EXAMPLES = [
    {"emoji": "☕", "name": "Cafetería", "goal": 8, "reward": "Un café gratis", "color": "#6B3E26"},
    {"emoji": "🥐", "name": "Panadería", "goal": 8, "reward": "Un pan dulce", "color": "#C8792B"},
    {"emoji": "💈", "name": "Barbería", "goal": 6, "reward": "Un corte gratis", "color": "#1F2A44"},
    {"emoji": "🍦", "name": "Heladería", "goal": 8, "reward": "Un helado", "color": "#E86A92"},
    {"emoji": "🚗", "name": "Lavadero", "goal": 6, "reward": "Un lavado", "color": "#1C6DD0"},
    {"emoji": "🏋️", "name": "Gimnasio", "goal": 10, "reward": "Una clase", "color": "#2E7D5B"},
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

FOUNDER_SPOTS = 10

PLANS = [
    {
        "key": "fundador",
        "name": "Fundadores",
        "price": "39.900",
        "period": "/mes",
        "tag": "Precio fijo para siempre",
        "desc": "Solo para los primeros 10 negocios que confíen en nosotros.",
        "features": [
            "Todo lo del plan Mensual",
            "Precio congelado mientras sigas activo",
            "Acompañamiento directo por WhatsApp",
        ],
        "highlight": True,
    },
    {
        "key": "mensual",
        "name": "Mensual",
        "price": "59.900",
        "period": "/mes",
        "tag": "Sin permanencia",
        "desc": "Todo para que tus clientes vuelvan.",
        "features": [
            "Tarjeta web y Google Wallet",
            "Póster con QR y imagen para redes",
            "Escáner para tu equipo",
            "Métricas de visitas y regreso",
        ],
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
    {
        "key": "pro",
        "name": "Pro",
        "price": "89.900",
        "period": "/mes",
        "tag": "Próximamente · Apple Wallet",
        "soon": True,
        "desc": "Para negocios con más movimiento.",
        "features": [
            "Todo lo del plan Mensual",
            "Apple Wallet con tu marca",
            "Equipo con varias cajas",
            "Soporte prioritario",
        ],
    },
]

FEATURES = [
    {
        "icon": "🔔",
        "title": "Avisos solos",
        "text": "“Te falta 1 sello” en la pantalla de bloqueo.",
    },
    {"icon": "👥", "title": "Tu equipo", "text": "Invita cajeros; no ven tus números."},
    {
        "icon": "🎁",
        "title": "Premios claros",
        "text": "Canje con confirmación y sobrantes guardados.",
    },
    {
        "icon": "🔒",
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
        "a": "Desde $59.900 al mes, sin permanencia. Los primeros 10 negocios tienen precio de fundador: $39.900 al mes para siempre. Antes de decidir te visitamos o hacemos una videollamada gratis.",
    },
    {
        "q": "¿Cómo empiezo?",
        "a": "Agenda una demo. Vamos a tu local o hacemos una videollamada, diseñamos tu tarjeta y te "
        "entregamos el acceso con tu usuario y contraseña.",
    },
]


def founder_spots_left() -> int:
    from apps.businesses.models import Business

    return max(0, FOUNDER_SPOTS - Business.objects.count())


def landing(request, form=None):
    from apps.programs.views import stamp_svgs

    from .forms import LeadForm

    svgs = stamp_svgs()
    ctx = {
        "examples": EXAMPLES,
        "steps": STEPS,
        "features": [f | {"delay": i * 0.08} for i, f in enumerate(FEATURES)],
        "faqs": FAQS,
        "lead_form": form or LeadForm(),
        "plans": PLANS,
        "founder_left": founder_spots_left(),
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
