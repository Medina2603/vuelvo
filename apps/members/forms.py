from django import forms


class EnrollForm(forms.Form):
    name = forms.CharField(label="Tu nombre", max_length=80)
    email = forms.EmailField(label="Tu correo")
    phone = forms.CharField(label="Celular (opcional)", max_length=30, required=False)
    consent = forms.BooleanField(
        label="",
        required=True,
        error_messages={"required": "Necesitamos tu autorización para crear la tarjeta."},
    )
    marketing_opt_in = forms.BooleanField(
        label="Quiero recibir promociones y novedades", required=False
    )
    # Honeypot: real people never see or fill it.
    website = forms.CharField(
        required=False, widget=forms.TextInput(attrs={"tabindex": "-1", "autocomplete": "off"})
    )

    def clean_phone(self):
        phone = self.cleaned_data.get("phone", "").strip()
        digits = "".join(ch for ch in phone if ch.isdigit())
        if phone and not 7 <= len(digits) <= 15:
            raise forms.ValidationError("Escribe un número de celular válido.")
        return phone

    @property
    def is_bot(self):
        return bool(self.data.get("website"))


class StaffEnrollForm(forms.Form):
    name = forms.CharField(label="Nombre", max_length=80)
    email = forms.EmailField(label="Correo")
    phone = forms.CharField(label="Celular (opcional)", max_length=30, required=False)
    consent = forms.BooleanField(
        label="El cliente autorizó el tratamiento de sus datos (Ley 1581 de 2012)",
        required=True,
        error_messages={"required": "El cliente debe autorizar el tratamiento de datos."},
    )


class AdjustForm(forms.Form):
    delta = forms.IntegerField(label="Sellos (+ o -)", min_value=-100, max_value=100)
    note = forms.CharField(label="Motivo", max_length=200)

    def clean_delta(self):
        delta = self.cleaned_data["delta"]
        if delta == 0:
            raise forms.ValidationError("El ajuste no puede ser 0.")
        return delta
