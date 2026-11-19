import factory

from apps.accounts.models import User
from apps.businesses.models import Membership
from apps.businesses.services import create_business
from apps.members.models import Member


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User
        skip_postgeneration_save = True

    email = factory.Sequence(lambda n: f"user{n}@example.com")
    first_name = factory.Faker("first_name", locale="es_CO")
    password = factory.PostGenerationMethodCall("set_password", "clave-segura-123")

    @factory.post_generation
    def _save(obj, create, extracted, **kwargs):
        if create:
            obj.save()


def make_business(owner=None, name="Panadería Sol", category="bakery", **extra):
    owner = owner or UserFactory()
    return create_business(owner, name=name, category=category, **extra)


def add_staff(business, user=None):
    user = user or UserFactory()
    Membership.objects.create(user=user, business=business, role=Membership.STAFF)
    return user


class MemberFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Member

    name = factory.Faker("name", locale="es_CO")
    email = factory.Sequence(lambda n: f"cliente{n}@example.com")
    program = factory.LazyAttribute(lambda o: o.business.program)
    consent_at = factory.Faker("date_time_this_year", tzinfo=__import__("datetime").UTC)
