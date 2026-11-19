import pytest
from django.core.cache import cache

from .factories import MemberFactory, UserFactory, add_staff, make_business


@pytest.fixture(autouse=True)
def _run_on_commit_immediately(monkeypatch):
    """Tests run inside a transaction that never commits; run enqueued tasks right away."""
    from apps.core import tasks_util

    monkeypatch.setattr(tasks_util.transaction, "on_commit", lambda fn, *a, **k: fn())


@pytest.fixture(autouse=True)
def _clear_cache():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def owner(db):
    return UserFactory(email="duena@example.com", first_name="Marta")


@pytest.fixture
def business(owner):
    return make_business(owner)


@pytest.fixture
def program(business):
    return business.program


@pytest.fixture
def staff_user(business):
    return add_staff(business, UserFactory(email="cajero@example.com"))


@pytest.fixture
def other_business(db):
    return make_business(name="Barbería Norte", category="barber")


@pytest.fixture
def member(business):
    return MemberFactory(business=business)


@pytest.fixture
def other_member(other_business):
    return MemberFactory(business=other_business)


@pytest.fixture
def owner_client(client, owner, business):
    client.force_login(owner)
    return client


@pytest.fixture
def staff_client(client, staff_user):
    client.force_login(staff_user)
    return client
