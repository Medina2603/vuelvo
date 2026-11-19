from django.http import HttpResponse, JsonResponse
from django.shortcuts import render

EXAMPLES = [
    {"emoji": "☕", "name": "Cafetería", "goal": 8, "reward": "Un café gratis", "color": "#6B3E26"},
    {"emoji": "🥐", "name": "Panadería", "goal": 8, "reward": "Un pan dulce", "color": "#C8792B"},
    {"emoji": "💈", "name": "Barbería", "goal": 6, "reward": "Un corte gratis", "color": "#1F2A44"},
    {"emoji": "🍦", "name": "Heladería", "goal": 8, "reward": "Un helado", "color": "#E86A92"},
    {"emoji": "🚗", "name": "Lavadero", "goal": 6, "reward": "Un lavado", "color": "#1C6DD0"},
    {"emoji": "🏋️", "name": "Gimnasio", "goal": 10, "reward": "Una clase", "color": "#2E7D5B"},
]


def landing(request):
    return render(request, "public/landing.html", {"examples": EXAMPLES})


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
