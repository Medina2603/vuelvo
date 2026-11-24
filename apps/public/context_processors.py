def platform(request):
    """Small counters for the admin (/plataforma/) sidebar. Empty everywhere else."""
    user = getattr(request, "user", None)
    if not (request.path.startswith("/plataforma/") and user and user.is_staff):
        return {}
    from .models import Lead

    return {"nav_new_leads": Lead.objects.filter(status="nuevo").count()}
