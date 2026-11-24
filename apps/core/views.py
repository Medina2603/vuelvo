import hmac

from django.conf import settings
from django.http import Http404, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt

from .models import StoredFile


def media(request, path):
    """Serve files stored by DatabaseStorage. Names are unguessable or public by design."""
    obj = StoredFile.objects.filter(name=path).only("content", "content_type").first()
    if obj is None:
        raise Http404
    response = HttpResponse(bytes(obj.content), content_type=obj.content_type)
    response["Cache-Control"] = "public, max-age=86400"
    return response


@csrf_exempt
@never_cache
def cron(request):
    """Periodic jobs for hosts without a worker. Call it from a free cron (cron-job.org).

    GET /cron/?key=<CRON_SECRET>
    """
    key = request.GET.get("key", "")
    if not settings.CRON_SECRET or not hmac.compare_digest(key, settings.CRON_SECRET):
        raise Http404
    from apps.businesses.services import send_payment_reminders
    from apps.stamps.services import expire_rewards

    return JsonResponse(
        {
            "ok": True,
            "expired_rewards": expire_rewards(),
            "payment_reminders": send_payment_reminders(),
        }
    )
