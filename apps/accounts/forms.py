from django import forms
from django.contrib.auth import authenticate, password_validation
from django.contrib.auth.forms import AuthenticationForm

from .models import User


class RegisterForm(forms.Form):
    signup_code = forms.CharField(
        label="Código de acceso",
        max_length=60,
        required=False,
        help_text="Te lo damos al contratar SelloClub.",
    )
    first_name = forms.CharField(label="Tu nombre", max_length=60)
    email = forms.EmailField(label="Correo")
    password = forms.CharField(label="Contraseña", widget=forms.PasswordInput, min_length=8)

    def __init__(self, *args, require_code=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_code = require_code
        if not require_code:
            del self.fields["signup_code"]

    def clean_signup_code(self):
        from django.conf import settings

        code = self.cleaned_data.get("signup_code", "").strip()
        if self.require_code and code != settings.SIGNUP_CODE:
            raise forms.ValidationError("Código de acceso incorrecto.")
        return code

    def clean_email(self):
        email = self.cleaned_data["email"].lower().strip()
        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("Ya existe una cuenta con este correo. Ingresa.")
        return email

    def clean(self):
        data = super().clean()
        if data.get("password"):
            user = User(email=data.get("email", ""), first_name=data.get("first_name", ""))
            password_validation.validate_password(data["password"], user)
        return data

    def save(self):
        d = self.cleaned_data
        return User.objects.create_user(d["email"], d["password"], first_name=d["first_name"])


class LoginForm(AuthenticationForm):
    username = forms.EmailField(label="Correo", widget=forms.EmailInput(attrs={"autofocus": True}))

    error_messages = {
        "invalid_login": "Correo o contraseña incorrectos.",
        "inactive": "Esta cuenta está inactiva.",
    }

    def clean(self):
        email = (self.cleaned_data.get("username") or "").lower()
        password = self.cleaned_data.get("password")
        if email and password:
            self.user_cache = authenticate(self.request, username=email, password=password)
            if self.user_cache is None:
                raise self.get_invalid_login_error()
            self.confirm_login_allowed(self.user_cache)
        return self.cleaned_data
