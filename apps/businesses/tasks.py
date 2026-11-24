from celery import shared_task


@shared_task
def payment_reminders_task():
    from .services import send_payment_reminders

    return send_payment_reminders()
