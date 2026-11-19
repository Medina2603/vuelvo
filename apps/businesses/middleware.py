from django.utils.functional import SimpleLazyObject

SESSION_KEY = "current_business_id"


def _resolve(request):
    """Return (business, membership) for the logged-in user, or (None, None)."""
    user = getattr(request, "user", None)
    if not user or not user.is_authenticated:
        return None, None
    memberships = (
        user.memberships.select_related("business")
        .filter(business__is_active=True)
        .order_by("created_at")
    )
    wanted = request.session.get(SESSION_KEY)
    membership = None
    if wanted:
        membership = memberships.filter(business_id=wanted).first()
    if membership is None:
        membership = memberships.first()
        if membership:
            request.session[SESSION_KEY] = str(membership.business_id)
    if membership is None:
        return None, None
    return membership.business, membership


class CurrentBusinessMiddleware:
    """Sets request.business / request.membership from the user's memberships (tenant scope)."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        cache = {}

        def get(index):
            if "value" not in cache:
                cache["value"] = _resolve(request)
            return cache["value"][index]

        request.business = SimpleLazyObject(lambda: get(0))
        request.membership = SimpleLazyObject(lambda: get(1))
        return self.get_response(request)


def current_business(request):
    """Unwrap the lazy object; returns None when the user has no business."""
    business = request.business
    return business if business else None
