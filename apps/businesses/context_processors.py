from django.conf import settings


def business(request):
    ctx = {
        "APP_NAME": settings.APP_NAME,
        "APPLE_WALLET_ENABLED": settings.APPLE_WALLET_ENABLED,
        "GOOGLE_WALLET_ENABLED": settings.GOOGLE_WALLET_ENABLED,
        "PUBLIC_SIGNUP": settings.PUBLIC_SIGNUP,
        "WALLETS_VISIBLE": settings.WALLETS_VISIBLE,
        "GOOGLE_WALLET_VISIBLE": settings.WALLETS_VISIBLE or settings.GOOGLE_WALLET_VISIBLE,
        "CONTACT_WHATSAPP": settings.CONTACT_WHATSAPP,
        "BOOKING_URL": settings.BOOKING_URL,
        "PRIVACY": {
            "owner": settings.PRIVACY_OWNER,
            "owner_id": settings.PRIVACY_OWNER_ID,
            "email": settings.PRIVACY_EMAIL or settings.CONTACT_EMAIL,
            "phone": settings.PRIVACY_PHONE,
            "city": settings.PRIVACY_CITY,
        },
    }
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated and hasattr(request, "business"):
        biz = request.business if request.business else None
        ctx["current_business"] = biz
        ctx["current_membership"] = request.membership if biz else None
        ctx["is_owner"] = bool(biz and request.membership.is_owner)
        ctx["user_businesses"] = [m.business for m in user.memberships.select_related("business")]
    return ctx
