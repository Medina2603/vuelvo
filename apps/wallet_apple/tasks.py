from celery import shared_task
from django.conf import settings
from django.utils import timezone


@shared_task
def push_apple_updates(member_id: str) -> int:
    """Mark the pass as updated and ping every registered device. Removes dead tokens (410)."""
    from apps.members.models import Member

    from .apns import send_pushes
    from .models import AppleDeviceRegistration

    if not settings.APPLE_WALLET_ENABLED:
        return 0
    Member.objects.filter(pk=member_id).update(pass_updated_at=timezone.now())
    registrations = list(AppleDeviceRegistration.objects.filter(member_id=member_id))
    if not registrations:
        return 0
    results = send_pushes(sorted({r.push_token for r in registrations}))
    gone = [token for token, status in results.items() if status == 410]
    if gone:
        AppleDeviceRegistration.objects.filter(member_id=member_id, push_token__in=gone).delete()
    return sum(1 for s in results.values() if s == 200)
