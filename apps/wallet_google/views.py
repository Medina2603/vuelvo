from django.conf import settings
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect

from apps.members.models import Member
from apps.members.tokens import check_card_token

from .services import save_url


def save(request, serial):
    """'Add to Google Wallet' button: build a signed JWT and redirect to Google."""
    if not settings.GOOGLE_WALLET_ENABLED:
        raise Http404("Google Wallet no está configurado.")
    member = get_object_or_404(
        Member.objects.select_related("program", "business"), serial_number=serial, is_active=True
    )
    if not check_card_token(member, request.GET.get("t", "")):
        raise Http404
    return redirect(save_url(member))
