from datetime import date, timedelta

import pytest
from django.core import mail

from apps.businesses.models import Business, PaymentReminder
from apps.businesses.services import send_payment_reminders

TODAY = date(2026, 12, 10)


@pytest.fixture
def paying(business):
    Business.objects.filter(pk=business.pk).update(monthly_price=59900)
    business.refresh_from_db()
    return business


def set_paid_until(business, days):
    Business.objects.filter(pk=business.pk).update(paid_until=TODAY + timedelta(days=days))


def test_reminds_five_days_before_once(paying):
    set_paid_until(paying, 5)
    assert send_payment_reminders(TODAY) == {"soon": 1, "overdue": 0}
    assert len(mail.outbox) == 1
    msg = mail.outbox[0]
    assert msg.to == [paying.owner.email]
    assert "vence en 5 días" in msg.subject
    html = msg.alternatives[0][0]
    assert "$59.900" in html and "/app/plan/" in html
    # running again (same day or the next days of the period) sends nothing new
    assert send_payment_reminders(TODAY) == {"soon": 0, "overdue": 0}
    assert send_payment_reminders(TODAY + timedelta(days=2)) == {"soon": 0, "overdue": 0}
    assert len(mail.outbox) == 1


def test_says_tomorrow_when_one_day_left(paying):
    set_paid_until(paying, 1)
    send_payment_reminders(TODAY)
    assert "vence mañana" in mail.outbox[0].subject


def test_not_too_early(paying):
    set_paid_until(paying, 6)
    assert send_payment_reminders(TODAY) == {"soon": 0, "overdue": 0}


def test_overdue_reminder_with_suspension_date(paying):
    set_paid_until(paying, -1)
    assert send_payment_reminders(TODAY) == {"soon": 0, "overdue": 1}
    msg = mail.outbox[0]
    assert "vencido" in msg.subject
    assert "14 de diciembre" in msg.alternatives[0][0]  # paid_until (9 dic) + 5 days grace
    assert send_payment_reminders(TODAY + timedelta(days=1)) == {"soon": 0, "overdue": 0}


def test_new_period_gets_new_reminders(paying):
    set_paid_until(paying, 3)
    send_payment_reminders(TODAY)
    set_paid_until(paying, 33)  # paid one more month
    assert send_payment_reminders(TODAY + timedelta(days=30)) == {"soon": 1, "overdue": 0}
    assert PaymentReminder.objects.filter(business=paying).count() == 2


@pytest.mark.parametrize(
    "changes",
    [{"monthly_price": 0}, {"is_active": False}, {"paid_until": None}],
)
def test_skips_free_suspended_or_never_paid(paying, changes):
    set_paid_until(paying, 2)
    Business.objects.filter(pk=paying.pk).update(**changes)
    assert send_payment_reminders(TODAY) == {"soon": 0, "overdue": 0}
    assert not mail.outbox


def test_stops_after_grace_period(paying):
    set_paid_until(paying, -6)
    assert send_payment_reminders(TODAY) == {"soon": 0, "overdue": 0}


def test_failed_delivery_is_retried(paying, monkeypatch):
    from apps.businesses import services

    set_paid_until(paying, 4)
    monkeypatch.setattr(services, "_send_payment_reminder", lambda *a: False)
    assert send_payment_reminders(TODAY) == {"soon": 0, "overdue": 0}
    assert not PaymentReminder.objects.exists()
    monkeypatch.undo()
    assert send_payment_reminders(TODAY) == {"soon": 1, "overdue": 0}


def test_cron_endpoint_runs_reminders(client, settings, paying):
    from django.utils import timezone

    settings.CRON_SECRET = "s3cret"
    Business.objects.filter(pk=paying.pk).update(
        paid_until=timezone.localdate() + timedelta(days=2)
    )
    r = client.get("/cron/?key=s3cret")
    assert r.status_code == 200
    assert r.json()["payment_reminders"] == {"soon": 1, "overdue": 0}
