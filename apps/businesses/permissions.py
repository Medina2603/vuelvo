"""Tenant guards. Every private view must use one of these."""

from functools import wraps

from django.contrib.auth.mixins import AccessMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect


def _has_business(request):
    return bool(request.business)


def _suspended(request):
    from django.conf import settings
    from django.shortcuts import render

    from .plan import whatsapp_paid_url, whatsapp_pay_url

    ctx = {
        "payment_link": settings.PAYMENT_LINK_URL,
        "payment_instructions": settings.PAYMENT_INSTRUCTIONS,
        "whatsapp_paid": whatsapp_paid_url(request.business) if settings.CONTACT_WHATSAPP else "",
        "whatsapp_pay": whatsapp_pay_url(request.business) if settings.CONTACT_WHATSAPP else "",
    }
    return render(request, "businesses/suspended.html", ctx, status=403)


def business_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            from django.contrib.auth.views import redirect_to_login

            return redirect_to_login(request.get_full_path())
        if not _has_business(request):
            return redirect("businesses:onboarding")
        if not request.business.is_active:
            return _suspended(request)
        return view(request, *args, **kwargs)

    return wrapper


def owner_required(view):
    @wraps(view)
    @business_required
    def wrapper(request, *args, **kwargs):
        if not request.membership.is_owner:
            raise PermissionDenied("Solo el dueño puede ver esta sección.")
        return view(request, *args, **kwargs)

    return wrapper


class BusinessRequiredMixin(AccessMixin):
    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        if not _has_business(request):
            return redirect("businesses:onboarding")
        if not request.business.is_active:
            return _suspended(request)
        return super().dispatch(request, *args, **kwargs)


class OwnerRequiredMixin(BusinessRequiredMixin):
    def dispatch(self, request, *args, **kwargs):
        if (
            request.user.is_authenticated
            and _has_business(request)
            and not request.membership.is_owner
        ):
            raise PermissionDenied("Solo el dueño puede ver esta sección.")
        return super().dispatch(request, *args, **kwargs)
