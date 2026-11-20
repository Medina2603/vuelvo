from django import forms

from apps.core.colors import HEX_RE

from .categories import STAMP_ICONS
from .models import LoyaltyProgram

MAX_LOGO_BYTES = 2 * 1024 * 1024


class ProgramForm(forms.ModelForm):
    logo = forms.ImageField(label="Logo del negocio", required=False)
    stamp_icon = forms.ChoiceField(label="Ícono del sello", choices=STAMP_ICONS)
    pattern = forms.ChoiceField(
        label="Fondo de la tarjeta", choices=LoyaltyProgram.PATTERN_CHOICES, required=False
    )

    class Meta:
        model = LoyaltyProgram
        fields = [
            "name",
            "stamps_required",
            "reward_title",
            "reward_description",
            "stamp_icon",
            "background_color",
            "foreground_color",
            "label_color",
            "pattern",
            "welcome_stamps",
            "allow_multiple_stamps",
            "max_stamps_per_visit",
            "stamp_cooldown_minutes",
            "reward_expiration_days",
            "terms",
        ]
        widgets = {
            "terms": forms.Textarea(attrs={"rows": 3}),
            "reward_description": forms.TextInput(),
        }
        help_texts = {
            "stamp_cooldown_minutes": "Evita sellos dobles. 0 = sin límite.",
            "reward_expiration_days": "Opcional. Si lo dejas vacío, el premio no vence.",
            "welcome_stamps": "Regala 0, 1 o 2 sellos al inscribirse.",
        }

    def clean_pattern(self):
        return self.cleaned_data.get("pattern") or self.instance.pattern or "dots"

    def clean_stamps_required(self):
        value = self.cleaned_data["stamps_required"]
        if not 3 <= value <= 20:
            raise forms.ValidationError("La meta debe estar entre 3 y 20 sellos.")
        return value

    def clean_reward_title(self):
        value = (self.cleaned_data.get("reward_title") or "").strip()
        if not value:
            raise forms.ValidationError("Escribe qué gana el cliente al completar la tarjeta.")
        return value

    def _clean_color(self, field):
        value = (self.cleaned_data.get(field) or "").strip()
        if not HEX_RE.match(value):
            raise forms.ValidationError("Usa un color en formato #RRGGBB.")
        return value.upper()

    def clean_background_color(self):
        return self._clean_color("background_color")

    def clean_foreground_color(self):
        return self._clean_color("foreground_color")

    def clean_label_color(self):
        return self._clean_color("label_color")

    def clean_logo(self):
        logo = self.cleaned_data.get("logo")
        if logo and getattr(logo, "size", 0) > MAX_LOGO_BYTES:
            raise forms.ValidationError("El logo debe pesar menos de 2 MB.")
        return logo
