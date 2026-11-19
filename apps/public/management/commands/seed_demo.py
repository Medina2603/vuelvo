"""Create the demo business "Panadería Sol" with ~240 members and 12 weeks of realistic visits."""

import random
from datetime import timedelta
from zoneinfo import ZoneInfo

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.businesses.models import Business, Membership
from apps.businesses.services import create_business
from apps.members.models import Member
from apps.stamps.models import CardEvent

FIRST = [
    "Laura",
    "Andrés",
    "Camila",
    "Santiago",
    "Valentina",
    "Sebastián",
    "Daniela",
    "Mateo",
    "Mariana",
    "Nicolás",
    "Sofía",
    "Juan",
    "Isabella",
    "Felipe",
    "Gabriela",
    "Tomás",
    "Paula",
    "Alejandro",
    "Natalia",
    "David",
    "Manuela",
    "Samuel",
    "Luciana",
    "Esteban",
    "Carolina",
    "Julián",
    "Sara",
    "Diego",
    "Ana",
    "Miguel",
    "Juliana",
    "Carlos",
    "Lina",
    "Jorge",
    "Diana",
]
LAST = [
    "Gómez",
    "Rodríguez",
    "López",
    "Martínez",
    "García",
    "Pérez",
    "Sánchez",
    "Ramírez",
    "Torres",
    "Díaz",
    "Vargas",
    "Rojas",
    "Moreno",
    "Jiménez",
    "Muñoz",
    "Castro",
    "Ortiz",
    "Herrera",
    "Restrepo",
    "Ospina",
    "Cardona",
    "Mejía",
    "Zapata",
    "Arango",
]

# Relative weight of visits per local hour (bakery: breakfast and late-afternoon peaks).
HOUR_WEIGHTS = {
    6: 4,
    7: 10,
    8: 12,
    9: 8,
    10: 5,
    11: 3,
    12: 3,
    13: 2,
    14: 2,
    15: 3,
    16: 6,
    17: 8,
    18: 6,
    19: 3,
}
DAY_WEIGHTS = [8, 7, 7, 8, 10, 13, 9]  # Mon..Sun

DEMO_EMAIL = "demo@selloclub.co"
DEMO_PASSWORD = "demo12345"


class Command(BaseCommand):
    help = 'Crea el negocio de ejemplo "Panadería Sol" con clientes y 12 semanas de visitas.'

    def add_arguments(self, parser):
        parser.add_argument("--members", type=int, default=240)
        parser.add_argument("--seed", type=int, default=7)

    def handle(self, *args, **opts):
        rng = random.Random(opts["seed"])
        with transaction.atomic():
            business = self._business()
            self._members(business, opts["members"], rng)
        self.stdout.write(self.style.SUCCESS("Listo: Panadería Sol con datos de ejemplo."))
        self.stdout.write(f"  Dueña:   {DEMO_EMAIL} / {DEMO_PASSWORD}")
        self.stdout.write(f"  Cajero:  cajero@selloclub.co / {DEMO_PASSWORD}")
        self.stdout.write(f"  Inscripción pública: /u/{business.slug}/")

    def _business(self):
        Business.objects.filter(slug="panaderia-sol").delete()
        owner, _ = User.objects.get_or_create(email=DEMO_EMAIL, defaults={"first_name": "Marta"})
        owner.set_password(DEMO_PASSWORD)
        owner.save()
        staff, _ = User.objects.get_or_create(
            email="cajero@selloclub.co", defaults={"first_name": "Jhon"}
        )
        staff.set_password(DEMO_PASSWORD)
        staff.save()
        business = create_business(
            owner,
            name="Panadería Sol",
            category="bakery",
            city="Medellín",
            address="Cra. 43A #10-25, El Poblado",
            phone="604 444 5566",
            instagram="@panaderiasol",
        )
        Membership.objects.get_or_create(user=staff, business=business, defaults={"role": "staff"})
        program = business.program
        program.reward_title = "Un pan dulce gratis"
        program.reward_description = "Concha, croissant o mogolla. Válido todos los días."
        program.terms = "Un sello por compra mayor a $8.000. No acumulable con otras promociones."
        program.save()
        self._staff = [owner, staff]
        return business

    def _members(self, business, count, rng):
        tz = ZoneInfo(business.timezone)
        program = business.program
        now = timezone.now()
        start = now - timedelta(weeks=12)
        hours = list(HOUR_WEIGHTS)
        hour_w = list(HOUR_WEIGHTS.values())
        members, events = [], []
        used = set()
        for i in range(count):
            first, last = rng.choice(FIRST), rng.choice(LAST)
            email = f"{first}.{last}.{i}".lower()
            for a, b in zip("áéíóúñ", "aeioun", strict=True):
                email = email.replace(a, b)
            if email in used:
                continue
            used.add(email)
            # Profile: regular, occasional, one-off, lapsed (good customer who stopped coming)
            profile = rng.choices(
                ["regular", "occasional", "oneoff", "lapsed"], weights=[22, 38, 28, 12]
            )[0]
            joined = start + timedelta(days=rng.uniform(0, 80))
            if profile == "lapsed":
                joined = start + timedelta(days=rng.uniform(0, 20))
            m = Member(
                business=business,
                program=program,
                name=f"{first} {last}",
                email=f"{email}@ejemplo.co",
                phone=f"3{rng.randint(0, 2)}{rng.randint(10000000, 99999999)}",
                consent_at=joined,
                marketing_opt_in=rng.random() < 0.6,
                source=rng.choices(["poster", "link", "staff"], weights=[70, 15, 15])[0],
            )
            visit_days = self._visit_days(profile, joined, now, rng)
            visits = []
            for day in visit_days:
                local = day.astimezone(tz)
                dow_ok = rng.random() < DAY_WEIGHTS[local.weekday()] / 13
                if not dow_ok and visits:
                    continue
                hour = rng.choices(hours, weights=hour_w)[0]
                minute, second = rng.randint(0, 59), rng.randint(0, 59)
                when = local.replace(hour=hour, minute=minute, second=second)
                if when > now or when < joined:
                    continue
                visits.append(when)
            visits.sort()
            members.append((m, visits, joined))

        Member.objects.bulk_create([m for m, _, _ in members])
        required = program.stamps_required
        for m, visits, joined in members:
            Member.objects.filter(pk=m.pk).update(created_at=joined)
            current = 0
            for when in visits:
                events.append(
                    CardEvent(
                        member=m,
                        business=business,
                        staff=rng.choice(self._staff),
                        kind=CardEvent.STAMP,
                        stamps_delta=1,
                        created_at=when,
                    )
                )
                current += 1
                m.rewards_earned += 1 if current == required else 0
                if current >= required and rng.random() < 0.8:
                    redeem_at = when + timedelta(days=rng.randint(0, 6))
                    if redeem_at < timezone.now():
                        events.append(
                            CardEvent(
                                member=m,
                                business=business,
                                staff=rng.choice(self._staff),
                                kind=CardEvent.REDEEM,
                                stamps_delta=-required,
                                note=program.reward_title,
                                created_at=redeem_at,
                            )
                        )
                        current -= required
                        m.rewards_redeemed += 1
            m.current_stamps = current
            m.total_stamps = len(visits)
            m.total_visits = len(visits)
            m.first_visit_at = visits[0] if visits else None
            m.last_visit_at = visits[-1] if visits else None
            m.reward_available_at = visits[-1] if current >= required else None
            m.save(
                update_fields=[
                    "current_stamps",
                    "total_stamps",
                    "total_visits",
                    "first_visit_at",
                    "last_visit_at",
                    "rewards_earned",
                    "rewards_redeemed",
                    "reward_available_at",
                ]
            )
        CardEvent.objects.bulk_create(events, batch_size=1000)

    @staticmethod
    def _visit_days(profile, joined, now, rng):
        if profile == "oneoff":
            return [joined + timedelta(hours=rng.uniform(0, 2))]
        gap = {"regular": (2, 5), "occasional": (7, 16), "lapsed": (3, 7)}[profile]
        end = now if profile != "lapsed" else min(now, joined + timedelta(days=rng.uniform(25, 45)))
        days, t = [], joined
        while t < end:
            days.append(t)
            t += timedelta(days=rng.uniform(*gap))
        return days
