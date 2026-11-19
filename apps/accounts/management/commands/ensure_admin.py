"""Create the platform admin from ADMIN_EMAIL on startup (hosts without a shell, e.g. Render free).

The user is created without a password; a one-time "choose your password" link is printed to the
logs. Running it again does nothing once the admin has a password.
"""

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.accounts.models import User


class Command(BaseCommand):
    help = "Crea el administrador de la plataforma (ADMIN_EMAIL) e imprime el enlace de contraseña."

    def handle(self, *args, **options):
        email = (getattr(settings, "ADMIN_EMAIL", "") or "").strip().lower()
        if not email:
            return
        user, created = User.objects.get_or_create(
            email=email, defaults={"first_name": "Admin", "is_staff": True, "is_superuser": True}
        )
        if not (user.is_staff and user.is_superuser):
            user.is_staff = user.is_superuser = True
            user.save(update_fields=["is_staff", "is_superuser"])
        if created:
            user.set_unusable_password()
            user.save()
        if not user.has_usable_password():
            from apps.public.services import password_setup_url

            self.stdout.write(f"ADMIN PASSWORD LINK for {email}: {password_setup_url(user)}")
