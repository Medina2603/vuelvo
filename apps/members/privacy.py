"""Contact data (email, phone) belongs to the platform. Businesses only see name, code and stamps.

Search by email or phone must be an exact match, so staff can find a customer who tells them
their own contact, but nobody can browse or guess other customers' contact data.
"""

from django.db.models import Q


def contact_lookup(q: str) -> Q:
    """Q for exact email or phone matches (never partial)."""
    q = (q or "").strip()
    cond = Q(pk__in=[])
    if "@" in q:
        cond |= Q(email__iexact=q)
    digits = "".join(ch for ch in q if ch.isdigit())
    if len(digits) >= 7:
        cond |= Q(phone__endswith=digits[-10:])
    return cond


def mask_email(email: str) -> str:
    user, _, domain = email.partition("@")
    return f"{user[:1]}•••@{domain}" if domain else "•••"
