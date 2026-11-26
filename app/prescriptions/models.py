from datetime import timedelta

from django.db import models
from django.utils import timezone


class Patient(models.Model):
    full_name = models.CharField(max_length=120)
    cpr_number = models.CharField("CPR number", max_length=9, unique=True)  # fake national ID
    phone = models.CharField(max_length=20)
    date_of_birth = models.DateField()
    address = models.CharField(max_length=255)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return self.full_name


class Doctor(models.Model):
    full_name = models.CharField(max_length=120)
    license_number = models.CharField(max_length=20, unique=True)
    specialty = models.CharField(max_length=80)

    def __str__(self):
        return f"Dr. {self.full_name}"


class Pharmacy(models.Model):
    name = models.CharField(max_length=120)
    area = models.CharField(max_length=80)
    phone = models.CharField(max_length=20)

    class Meta:
        verbose_name_plural = "pharmacies"

    def __str__(self):
        return f"{self.name} ({self.area})"


class Medication(models.Model):
    name = models.CharField(max_length=120)
    strength = models.CharField(max_length=40)
    form = models.CharField(max_length=40)  # tablet, syrup, inhaler...

    def __str__(self):
        return f"{self.name} {self.strength} {self.form}"


class Prescription(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    patient = models.ForeignKey(Patient, on_delete=models.CASCADE, related_name="prescriptions")
    doctor = models.ForeignKey(Doctor, on_delete=models.PROTECT)
    medication = models.ForeignKey(Medication, on_delete=models.PROTECT)
    dosage = models.CharField(max_length=120)
    quantity = models.PositiveIntegerField()
    days_supply = models.PositiveIntegerField(default=30)
    refills_allowed = models.PositiveIntegerField(default=3)
    refills_used = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    issued_at = models.DateTimeField(default=timezone.now)
    next_refill_due = models.DateField(db_index=True)
    # Uploaded scan of the paper prescription. Stored on local disk on-prem,
    # moved to S3 in the AWS stage.
    scan = models.FileField(upload_to="scans/%Y/%m/", blank=True)

    class Meta:
        ordering = ["-issued_at"]

    def __str__(self):
        return f"Rx #{self.pk} {self.medication} for {self.patient}"

    @property
    def refills_left(self):
        return self.refills_allowed - self.refills_used

    def can_refill(self):
        return self.status == self.Status.ACTIVE and self.refills_left > 0

    def record_refill(self):
        self.refills_used += 1
        self.next_refill_due = timezone.localdate() + timedelta(days=self.days_supply)
        if self.refills_left == 0:
            self.status = self.Status.COMPLETED
        self.save(update_fields=["refills_used", "next_refill_due", "status"])


class DeliveryOrder(models.Model):
    class Status(models.TextChoices):
        NEW = "new", "New"
        SENT = "sent_to_pharmacy", "Sent to pharmacy"
        OUT = "out_for_delivery", "Out for delivery"
        DELIVERED = "delivered", "Delivered"

    prescription = models.ForeignKey(Prescription, on_delete=models.CASCADE, related_name="orders")
    pharmacy = models.ForeignKey(Pharmacy, on_delete=models.PROTECT)
    delivery_address = models.CharField(max_length=255)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Order #{self.pk} ({self.get_status_display()})"


class ReminderLog(models.Model):
    prescription = models.ForeignKey(Prescription, on_delete=models.CASCADE, related_name="reminders")
    channel = models.CharField(max_length=10, default="sms")
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-sent_at"]
