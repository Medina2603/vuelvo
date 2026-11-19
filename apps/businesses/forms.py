from django import forms

from .models import CATEGORY_CHOICES, Business, Membership

MAX_LOGO_BYTES = 2 * 1024 * 1024


class OnboardingBusinessForm(forms.Form):
    name = forms.CharField(label="¿Cómo se llama tu negocio?", max_length=80)
    category = forms.ChoiceField(label="¿Qué tipo de local es?", choices=CATEGORY_CHOICES)
    city = forms.CharField(label="Ciudad", max_length=80, required=False)


class BusinessSettingsForm(forms.ModelForm):
    class Meta:
        model = Business
        fields = [
            "name",
            "category",
            "logo",
            "address",
            "city",
            "phone",
            "instagram",
            "timezone",
            "consent_text",
            "privacy_text",
        ]
        widgets = {
            "consent_text": forms.Textarea(attrs={"rows": 3}),
            "privacy_text": forms.Textarea(attrs={"rows": 6}),
        }
        help_texts = {
            "consent_text": "Usa {negocio} para insertar el nombre. Vacío = texto "
            "por defecto (Ley 1581 de 2012).",
            "privacy_text": "Se muestra en la página de privacidad de tu club.",
        }

    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        if logo and hasattr(logo, "size") and logo.size > MAX_LOGO_BYTES:
            raise forms.ValidationError("El logo debe pesar menos de 2 MB.")
        return logo


class InviteForm(forms.Form):
    email = forms.EmailField(label="Correo de la persona")
    role = forms.ChoiceField(label="Rol", choices=Membership.ROLE_CHOICES, initial="staff")
