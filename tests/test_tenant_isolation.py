"""Cross-tenant access tests: a user of business A must never reach data of business B."""

import pytest
from django.urls import reverse


@pytest.fixture
def intruder_client(client, other_business):
    client.force_login(other_business.owner)
    return client


@pytest.mark.parametrize(
    "name,method",
    [
        ("members_app:detail", "get"),
        ("members_app:adjust", "post"),
        ("members_app:resend", "post"),
        ("members_app:delete", "post"),
    ],
)
def test_member_views_hidden_from_other_business(intruder_client, member, name, method):
    url = reverse(name, args=[member.pk])
    response = getattr(intruder_client, method)(url, {"delta": 1, "note": "x"})
    assert response.status_code == 404
    member.refresh_from_db()
    assert member.is_active and member.current_stamps == 0


def test_switch_to_foreign_business_404(intruder_client, business):
    assert intruder_client.post(reverse("businesses:switch", args=[business.id])).status_code == 404


def test_session_cannot_force_foreign_business(intruder_client, business, member):
    session = intruder_client.session
    session["current_business_id"] = str(business.id)
    session.save()
    response = intruder_client.get(reverse("members_app:list"))
    assert member.name not in response.content.decode()


def test_cancel_foreign_invite_does_nothing(intruder_client, business, owner):
    from apps.businesses.models import StaffInvite

    invite = StaffInvite.objects.create(business=business, email="a@example.com", invited_by=owner)
    intruder_client.post(reverse("businesses:cancel_invite", args=[invite.id]))
    assert StaffInvite.objects.filter(pk=invite.pk).exists()


def test_remove_foreign_membership_fails(intruder_client, staff_user):
    from apps.businesses.models import Membership

    m = Membership.objects.get(user=staff_user)
    intruder_client.post(reverse("businesses:remove_access", args=[m.id]))
    assert Membership.objects.filter(pk=m.pk).exists()


OWNER_ONLY = [
    "dashboard:home",
    "programs:editor",
    "programs:publish",
    "businesses:settings",
    "businesses:team",
    "members_app:export",
]


@pytest.mark.parametrize("name", OWNER_ONLY)
def test_staff_blocked_from_owner_views(staff_client, name):
    response = staff_client.get(reverse(name))
    if name == "dashboard:home":
        assert response.status_code == 302 and response.url == reverse("stamps:scanner")
    else:
        assert response.status_code == 403


PRIVATE = OWNER_ONLY + ["stamps:scanner", "members_app:list"]


@pytest.mark.parametrize("name", PRIVATE)
def test_anonymous_redirected_to_login(client, db, name):
    response = client.get(reverse(name))
    assert response.status_code == 302 and "/cuenta/ingresar/" in response.url


@pytest.mark.parametrize("name", PRIVATE)
def test_user_without_business_goes_to_onboarding(client, db, name):
    from .factories import UserFactory

    client.force_login(UserFactory())
    response = client.get(reverse(name))
    assert response.status_code == 302 and response.url == reverse("businesses:onboarding")
