from django.urls import reverse

from apps.accounts.models import User


def test_signup_code_required_when_set(client, db, settings):
    settings.SIGNUP_CODE = "CAFE2026"
    data = {"first_name": "Ana", "email": "ana@example.com", "password": "una-clave-larga-99"}
    r = client.post(reverse("accounts:register"), data | {"signup_code": "malo"})
    assert r.status_code == 200 and not User.objects.exists()
    r = client.post(reverse("accounts:register"), data | {"signup_code": "CAFE2026"})
    assert r.status_code == 302 and User.objects.filter(email="ana@example.com").exists()


def test_signup_code_not_needed_for_invited_staff(client, business, owner, settings):
    from apps.businesses.models import StaffInvite

    settings.SIGNUP_CODE = "CAFE2026"
    invite = StaffInvite.objects.create(business=business, email="c@example.com", invited_by=owner)
    r = client.post(
        reverse("accounts:register"),
        {
            "first_name": "C",
            "email": "c@example.com",
            "password": "una-clave-larga-99",
            "invitacion": invite.token,
        },
    )
    assert r.status_code == 302


def test_suspended_business_blocks_panel_and_api(owner_client, business, member):
    business.is_active = False
    business.save()
    r = owner_client.get(reverse("members_app:list"))
    assert r.status_code == 403 and "pausado" in r.content.decode()
    r = owner_client.post(
        reverse("stamps:api_lookup"), {"code": member.short_code}, content_type="application/json"
    )
    assert r.status_code == 403
    assert owner_client.get(reverse("members:join", args=[business.slug])).status_code == 404


def test_many_businesses_one_deployment(client, db):
    """Each client signs up and gets an isolated business on the same instance."""
    for i, name in enumerate(["Café Uno", "Barbería Dos"]):
        client.post(
            reverse("accounts:register"),
            {"first_name": "X", "email": f"dueno{i}@example.com", "password": "una-clave-larga-99"},
        )
        client.post(reverse("businesses:onboarding"), {"name": name, "category": "cafe"})
        client.logout()
    from apps.businesses.models import Business

    assert set(Business.objects.values_list("slug", flat=True)) == {"cafe-uno", "barberia-dos"}
