from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth import views as auth_views
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit

from apps.businesses.middleware import SESSION_KEY
from apps.businesses.models import StaffInvite
from apps.businesses.services import InviteError, accept_invite

from .forms import LoginForm, RegisterForm
from .tokens import any_password_token_generator


@ratelimit(key="ip", rate="20/h", method="POST", block=True)
def register(request):
    if request.user.is_authenticated:
        return redirect("dashboard:home")
    invite_token = request.GET.get("invitacion") or request.POST.get("invitacion")
    invite = StaffInvite.objects.filter(token=invite_token).first() if invite_token else None
    from django.conf import settings as conf

    if not conf.PUBLIC_SIGNUP and invite is None:
        messages.info(request, "Las cuentas se crean al contratar Vuelvo. Agenda una demo.")
        return redirect("/#demo")
    initial = {"email": invite.email} if invite else {}
    from django.conf import settings

    # Staff invited by a business never need the code; new businesses do when SIGNUP_CODE is set.
    require_code = bool(settings.SIGNUP_CODE) and invite is None
    form = RegisterForm(request.POST or None, initial=initial, require_code=require_code)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user, backend="django.contrib.auth.backends.ModelBackend")
        if invite:
            return redirect("accounts:accept_invite", token=invite.token)
        messages.success(request, f"¡Bienvenido, {user.display_name}! Creemos tu club.")
        return redirect("businesses:onboarding")
    return render(request, "accounts/register.html", {"form": form, "invite": invite})


@method_decorator(ratelimit(key="ip", rate="30/h", method="POST", block=True), name="post")
# Per account too, so many IPs cannot brute-force one password.
@method_decorator(
    ratelimit(key="post:username", rate="10/h", method="POST", block=True), name="post"
)
class LoginView(auth_views.LoginView):
    template_name = "accounts/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def get_success_url(self):
        url = self.get_redirect_url()
        if url:
            return url
        from django.urls import reverse

        user = self.request.user
        if user.is_staff and not user.memberships.exists():
            return reverse("platform:home")
        return reverse("dashboard:home")


# Reset emails: limit per IP and per address (protects inboxes and the daily email quota).
@method_decorator(ratelimit(key="ip", rate="5/h", method="POST", block=True), name="post")
@method_decorator(ratelimit(key="post:email", rate="3/h", method="POST", block=True), name="post")
class PasswordResetView(auth_views.PasswordResetView):
    template_name = "accounts/password_reset.html"
    email_template_name = "emails/password_reset.txt"
    html_email_template_name = "emails/password_reset.html"
    subject_template_name = "emails/password_reset_subject.txt"
    success_url = reverse_lazy("accounts:password_reset_done")

    @property
    def extra_email_context(self):
        from django.conf import settings

        return {"APP_NAME": settings.APP_NAME}


class PasswordChangeView(auth_views.PasswordChangeView):
    template_name = "accounts/password_change.html"
    success_url = reverse_lazy("dashboard:home")

    def form_valid(self, form):
        response = super().form_valid(form)
        user = self.request.user
        if user.must_change_password:
            user.must_change_password = False
            user.save(update_fields=["must_change_password"])
        messages.success(self.request, "Listo, cambiaste tu contraseña.")
        return response


class PasswordResetConfirmView(auth_views.PasswordResetConfirmView):
    template_name = "accounts/password_reset_confirm.html"
    token_generator = any_password_token_generator
    success_url = reverse_lazy("accounts:password_reset_complete")

    def form_valid(self, form):
        response = super().form_valid(form)
        form.user.must_change_password = False
        form.user.save(update_fields=["must_change_password"])
        return response


def accept_invite_view(request, token):
    invite = get_object_or_404(StaffInvite, token=token)
    if not request.user.is_authenticated:
        return render(request, "accounts/invite.html", {"invite": invite})
    if request.method == "POST":
        try:
            membership = accept_invite(invite, request.user)
        except InviteError as exc:
            messages.error(request, str(exc))
            return redirect("dashboard:home")
        request.session[SESSION_KEY] = str(membership.business_id)
        messages.success(request, f"Ya haces parte del equipo de {invite.business.name}.")
        return redirect("dashboard:home")
    return render(request, "accounts/invite.html", {"invite": invite})
