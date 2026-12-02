from django import forms

from apps.businesses.models import BILLING_PERIODS, MONTHLY, PAYMENT_METHODS

from .models import Lead

MANUAL_METHODS = [(k, v) for k, v in PAYMENT_METHODS if k != "wompi"]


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
            "plan",
            "referred_from",
        ]
        widgets = {
            "preference": forms.RadioSelect,
            "message": forms.Textarea(attrs={"rows": 2}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["preference"].label = "¿Cómo prefieres la demo?"
        self.fields["plan"].widget = forms.HiddenInput()
        self.fields["referred_from"].widget = forms.HiddenInput()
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
    owner_whatsapp = forms.CharField(
        label="WhatsApp del dueño", max_length=20, help_text="Ej. 300 123 4567"
    )
    password = forms.CharField(
        label="Contraseña inicial",
        min_length=8,
        max_length=60,
        help_text="Mínimo 8 caracteres. El dueño podrá cambiarla al entrar.",
    )
    business_name = forms.CharField(label="Nombre del negocio", max_length=80)
    category = forms.ChoiceField(
        label="Tipo de local", choices=Lead._meta.get_field("category").choices
    )
    city = forms.CharField(label="Ciudad", max_length=80, required=False)
    billing_months = forms.TypedChoiceField(
        label="Periodo de cobro",
        choices=BILLING_PERIODS,
        coerce=int,
        initial=MONTHLY,
        required=False,
        empty_value=MONTHLY,
    )
    monthly_price = forms.IntegerField(
        label="Valor del plan (COP)",
        min_value=0,
        required=False,
        initial=0,
        help_text="Lo que paga cada mes, o cada año si el plan es anual.",
    )
    first_payment = forms.BooleanField(label="Ya pagó el primer periodo", required=False)
    first_payment_method = forms.ChoiceField(
        label="Medio del primer pago", choices=[("", "—")] + MANUAL_METHODS, required=False
    )
    lead = forms.UUIDField(required=False, widget=forms.HiddenInput)

    def clean_monthly_price(self):
        return self.cleaned_data.get("monthly_price") or 0


class SetPasswordForm(forms.Form):
    password = forms.CharField(label="Nueva contraseña", min_length=8, max_length=60)


class PaymentForm(forms.Form):
    amount = forms.IntegerField(label="Valor pagado (COP)", min_value=0)
    paid_on = forms.DateField(
        label="Fecha del pago",
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        required=False,
    )
    method = forms.ChoiceField(label="Medio", choices=[("", "—")] + MANUAL_METHODS, required=False)
    months = forms.IntegerField(label="Meses que cubre", min_value=1, max_value=24, initial=1)

    def clean_paid_on(self):
        from django.utils import timezone

        day = self.cleaned_data.get("paid_on")
        if day and day > timezone.localdate():
            raise forms.ValidationError("La fecha del pago no puede ser futura.")
        return day

    note = forms.CharField(label="Nota", max_length=200, required=False)


class EditPaymentForm(forms.Form):
    amount = forms.IntegerField(label="Valor pagado (COP)", min_value=0)
    paid_on = forms.DateField(
        label="Fecha del pago", widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})
    )
    method = forms.ChoiceField(label="Medio", choices=[("", "—")] + MANUAL_METHODS, required=False)
    period_end = forms.DateField(
        label="Cubre hasta", widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"})
    )
    note = forms.CharField(label="Nota", max_length=200, required=False)

    def clean_paid_on(self):
        from django.utils import timezone

        day = self.cleaned_data["paid_on"]
        if day > timezone.localdate():
            raise forms.ValidationError("La fecha del pago no puede ser futura.")
        return day


class VoidPaymentForm(forms.Form):
    reason = forms.CharField(
        label="Motivo", max_length=200, help_text="Ej. lo registré dos veces, devolución."
    )


class BillingForm(forms.Form):
    owner_whatsapp = forms.CharField(label="WhatsApp del dueño", max_length=20, required=False)
    billing_months = forms.TypedChoiceField(
        label="Periodo de cobro",
        choices=BILLING_PERIODS,
        coerce=int,
        required=False,
        empty_value=MONTHLY,
    )
    monthly_price = forms.IntegerField(label="Valor del plan (COP)", min_value=0)
    plan_started_on = forms.DateField(
        label="Cliente desde",
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        required=False,
    )
    paid_until = forms.DateField(
        label="Pagado hasta",
        widget=forms.DateInput(format="%Y-%m-%d", attrs={"type": "date"}),
        required=False,
        help_text="Normalmente lo calculan los pagos; cámbialo solo para corregir.",
    )
    billing_notes = forms.CharField(label="Notas de cobro", max_length=200, required=False)
