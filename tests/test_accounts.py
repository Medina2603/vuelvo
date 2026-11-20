from django.core import mail
from django.urls import reverse

from apps.accounts.models import User
from apps.businesses.models import Business, Membership, StaffInvite
from apps.programs.models import LoyaltyProgram

from .factories import UserFactory


def test_register_logs_in_and_goes_to_onboarding(client, db):
    response = client.post(
        reverse("accounts:register"),
        {"first_name": "Ana", "email": "Ana@Example.com", "password": "una-clave-larga-99"},
    )
    assert response.status_code == 302
    assert response.url == reverse("businesses:onboarding")
    user = User.objects.get()
    assert user.email == "ana@example.com"
    assert client.get(reverse("dashboard:home")).url == reverse("businesses:onboarding")


def test_register_rejects_duplicate_email(client, owner):
    response = client.post(
        reverse("accounts:register"),
        {"first_name": "X", "email": owner.email, "password": "una-clave-larga-99"},
    )
    assert response.status_code == 200
    assert User.objects.count() == 1


def test_login_by_email(client, owner):
    response = client.post(
        reverse("accounts:login"), {"username": owner.email, "password": "clave-segura-123"}
    )
    assert response.status_code == 302


def test_onboarding_creates_business_program_and_owner_membership(client, owner):
    client.force_login(owner)
    response = client.post(
        reverse("businesses:onboarding"),
        {"name": "Café Luna", "category": "cafe", "city": "Medellín"},
    )
    assert response.status_code == 302
    assert "/app/tarjeta/" in response.url
    biz = Business.objects.get(name="Café Luna")
    assert biz.slug == "cafe-luna"
    assert Membership.objects.get(user=owner, business=biz).role == "owner"
    program = LoyaltyProgram.objects.get(business=biz)
    assert program.stamps_required == 8
    assert program.reward_title == "Un café gratis"
    assert program.stamp_icon == "coffee"


def test_unique_slugs(owner):
    from .factories import make_business

    a = make_business(owner, name="Sol")
    b = make_business(owner, name="Sol")
    assert a.slug != b.slug


def test_invite_flow(owner_client, business):
    response = owner_client.post(
        reverse("businesses:team"), {"email": "nuevo@example.com", "role": "staff"}
    )
    assert response.status_code == 302
    invite = StaffInvite.objects.get(business=business)
    assert len(mail.outbox) == 1
    assert invite.token in mail.outbox[0].body

    new_user = UserFactory(email="nuevo@example.com")
    owner_client.logout()
    owner_client.force_login(new_user)
    response = owner_client.post(reverse("accounts:accept_invite", args=[invite.token]))
    assert response.status_code == 302
    assert Membership.objects.get(user=new_user, business=business).role == "staff"
    invite.refresh_from_db()
    assert invite.accepted_at is not None


def test_invite_rejects_other_email(owner_client, business):
    owner_client.post(reverse("businesses:team"), {"email": "x@example.com", "role": "staff"})
    invite = StaffInvite.objects.get()
    intruder = UserFactory(email="intruso@example.com")
    owner_client.force_login(intruder)
    owner_client.post(reverse("accounts:accept_invite", args=[invite.token]))
    assert not Membership.objects.filter(user=intruder).exists()


def test_owner_can_remove_staff_but_not_self(owner_client, business, staff_user, owner):
    staff_m = Membership.objects.get(user=staff_user)
    owner_m = Membership.objects.get(user=owner)
    owner_client.post(reverse("businesses:remove_access", args=[owner_m.id]))
    assert Membership.objects.filter(pk=owner_m.pk).exists()
    owner_client.post(reverse("businesses:remove_access", args=[staff_m.id]))
    assert not Membership.objects.filter(pk=staff_m.pk).exists()


def test_switch_business(client, owner, business):
    from .factories import make_business

    second = make_business(owner, name="Sede 2")
    client.force_login(owner)
    client.post(reverse("businesses:switch", args=[second.id]))
    response = client.get(reverse("businesses:settings"))
    assert response.context["form"].instance == second


def test_login_with_stale_csrf_token_recovers(owner, db):
    from django.test import Client

    c = Client(enforce_csrf_checks=True)
    c.get(reverse("accounts:login"))
    r = c.post(
        reverse("accounts:login"),
        {
            "username": owner.email,
            "password": "clave-segura-123",
            "csrfmiddlewaretoken": "token-viejo",
        },
    )
    assert r.status_code == 302 and r.url.startswith(reverse("accounts:login"))
    r = c.get(r.url)
    assert "Escribe de nuevo tu correo" in r.content.decode()


def test_stale_csrf_when_already_logged_in_goes_to_panel(owner_client):
    from django.test import Client

    c = Client(enforce_csrf_checks=True)
    c.cookies = owner_client.cookies
    r = c.post(reverse("accounts:login"), {"csrfmiddlewaretoken": "x"})
    assert r.status_code == 302 and r.url == reverse("dashboard:home")
