"""Apple Wallet download + PassKit web service (SPEC §6.2). CSRF-exempt, token-authenticated."""

import hmac
import json
import logging
from datetime import UTC, datetime

from django.conf import settings
from django.core.exceptions import ValidationError
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils.http import http_date, parse_http_date_safe
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from apps.members.models import Member
from apps.members.tokens import check_card_token

from .builder import build_pkpass
from .models import AppleDeviceRegistration

logger = logging.getLogger("apps.wallet_apple.passkit")


def _require_enabled():
    if not settings.APPLE_WALLET_ENABLED:
        raise Http404("Apple Wallet no está configurado.")


def _pkpass_response(member) -> HttpResponse:
    response = HttpResponse(build_pkpass(member), content_type="application/vnd.apple.pkpass")
    response["Content-Disposition"] = "attachment; filename=tarjeta.pkpass"
    response["Last-Modified"] = http_date(member.pass_updated_at.timestamp())
    response["Cache-Control"] = "no-cache"
    return response


@require_GET
def walletwallet_install(request, serial):
    """'Add to Apple Wallet' when passes are signed by WalletWallet: create it, go to its page."""
    if not settings.WALLETWALLET_ENABLED:
        raise Http404
    member = get_object_or_404(
        Member.objects.select_related("program", "business"), serial_number=serial, is_active=True
    )
    if not check_card_token(member, request.GET.get("t", "")):
        raise Http404
    from django.shortcuts import redirect, render

    from .walletwallet import ensure_pass

    try:
        return redirect(ensure_pass(member))
    except Exception:  # WalletWalletError or network error
        logger.exception("WalletWallet install failed for %s", member.pk)
        return render(request, "errors/500.html", status=502)


@require_GET
def download(request, serial):
    """'Add to Apple Wallet' button target. Protected by the signed card token."""
    _require_enabled()
    member = get_object_or_404(
        Member.objects.select_related("program", "business"), serial_number=serial, is_active=True
    )
    if not check_card_token(member, request.GET.get("t", "")):
        raise Http404
    return _pkpass_response(member)


def _authorized_member(request, pass_type_id, serial):
    """Return the member if the ApplePass token matches, else None."""
    if pass_type_id != settings.APPLE_PASS_TYPE_ID:
        return None
    header = request.headers.get("Authorization", "")
    if not header.startswith("ApplePass "):
        return None
    token = header.removeprefix("ApplePass ").strip()
    try:
        member = Member.objects.select_related("program", "business").get(serial_number=serial)
    except (Member.DoesNotExist, ValueError, ValidationError):
        return None
    if not hmac.compare_digest(token, member.apple_auth_token):
        return None
    return member


@csrf_exempt
@require_http_methods(["POST", "DELETE"])
def registration(request, device_id, pass_type_id, serial):
    _require_enabled()
    member = _authorized_member(request, pass_type_id, serial)
    if member is None:
        return HttpResponse(status=401)
    if request.method == "DELETE":
        AppleDeviceRegistration.objects.filter(
            device_library_identifier=device_id, member=member
        ).delete()
        return HttpResponse(status=200)
    try:
        push_token = json.loads(request.body or b"{}").get("pushToken", "")
    except (ValueError, AttributeError):
        push_token = ""
    if not push_token:
        return HttpResponse(status=400)
    _, created = AppleDeviceRegistration.objects.update_or_create(
        device_library_identifier=device_id, member=member, defaults={"push_token": push_token}
    )
    return HttpResponse(status=201 if created else 200)


def _tag(dt) -> str:
    """Integer timestamp in microseconds, so updates within the same second are not missed."""
    return str(int(dt.timestamp() * 1_000_000))


@require_GET
def serials_for_device(request, device_id, pass_type_id):
    _require_enabled()
    if pass_type_id != settings.APPLE_PASS_TYPE_ID:
        return HttpResponse(status=404)
    members = Member.objects.filter(apple_registrations__device_library_identifier=device_id)
    since = request.GET.get("passesUpdatedSince")
    if since and since.isdigit():
        tag = datetime.fromtimestamp(int(since) / 1_000_000, tz=UTC)
        members = members.filter(pass_updated_at__gt=tag)
    rows = list(members.values_list("serial_number", "pass_updated_at").distinct())
    if not rows:
        return HttpResponse(status=204)
    last = max(updated for _, updated in rows)
    return JsonResponse({"serialNumbers": [str(s) for s, _ in rows], "lastUpdated": _tag(last)})


@require_GET
def latest_pass(request, pass_type_id, serial):
    _require_enabled()
    member = _authorized_member(request, pass_type_id, serial)
    if member is None:
        return HttpResponse(status=401)
    since = parse_http_date_safe(request.headers.get("If-Modified-Since", ""))
    if since is not None and int(member.pass_updated_at.timestamp()) <= since:
        return HttpResponse(status=304)
    return _pkpass_response(member)


@csrf_exempt
@require_POST
def log(request):
    try:
        logs = json.loads(request.body or b"{}").get("logs", [])
    except ValueError:
        logs = []
    for line in logs[:50]:
        logger.warning("PassKit: %s", str(line)[:500])
    return HttpResponse(status=200)
