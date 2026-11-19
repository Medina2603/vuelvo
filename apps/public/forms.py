from django import forms

from .models import Lead


class LeadForm(forms.ModelForm):
    website = forms.CharField(required=False)  # honeypot

    class Meta:
        model = Lead
        fields = [
            "name",
            "business_name",
            "category",
            "city",
            "phone",
            "email",
            "preference",
            "message",
        ]
        widgets = {
            "preference": forms.RadioSelect,
            "message": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["preference"].label = "¿Cómo prefieres la demo?"
        self.fields["message"].label = "¿Algo más? (opcional)"
        self.fields["email"].label = "Correo (opcional)"
        self.fields["category"].choices = [("", "Elige uno")] + list(
            self.fields["category"].choices
        )[1:]

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        if not 7 <= len("".join(ch for ch in phone if ch.isdigit())) <= 15:
            raise forms.ValidationError("Escribe un número de WhatsApp válido.")
        return phone


class NewClientForm(forms.Form):
    owner_name = forms.CharField(label="Nombre del dueño", max_length=60)
    owner_email = forms.EmailField(label="Correo del dueño (será su usuario)")
    business_name = forms.CharField(label="Nombre del negocio", max_length=80)
    category = forms.ChoiceField(
        label="Tipo de local", choices=Lead._meta.get_field("category").choices
    )
    city = forms.CharField(label="Ciudad", max_length=80, required=False)
    lead = forms.UUIDField(required=False, widget=forms.HiddenInput)
