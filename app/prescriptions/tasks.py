"""
Background jobs. They run in the Celery worker process, not in the web process,
so a slow job never blocks a patient's page load.
"""
import logging
import time
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from .models import DeliveryOrder, Prescription, ReminderLog

log = logging.getLogger(__name__)


@shared_task
def send_refill_reminders():
    """Scheduled by Celery beat. Reminds patients whose refill is due within 3 days."""
    today = timezone.localdate()
    yesterday = timezone.now() - timedelta(days=1)
    due = (
        Prescription.objects.filter(
            status=Prescription.Status.ACTIVE,
            next_refill_due__lte=today + timedelta(days=3),
        )
        .exclude(reminders__sent_at__gte=yesterday)
        .select_related("patient", "medication")[:500]
    )
    sent = 0
    for rx in due:
        # A real system would call an SMS gateway here. We only log it.
        log.info("SMS to %s: refill for %s due %s", rx.patient.phone, rx.medication, rx.next_refill_due)
        ReminderLog.objects.create(prescription=rx, channel="sms")
        sent += 1
    log.info("refill reminders sent: %d", sent)
    return sent


@shared_task(bind=True, max_retries=3, default_retry_delay=10)
def notify_pharmacy(self, order_id):
    """Queued when a patient requests a refill. Pretends to call the pharmacy's system."""
    order = DeliveryOrder.objects.select_related("pharmacy").get(pk=order_id)
    time.sleep(2)  # simulate a slow external API call
    order.status = DeliveryOrder.Status.SENT
    order.save(update_fields=["status", "updated_at"])
    log.info("order %s sent to %s", order.pk, order.pharmacy)
    return order.pk
