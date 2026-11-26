from django.contrib import admin

from .models import DeliveryOrder, Doctor, Medication, Patient, Pharmacy, Prescription, ReminderLog


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = ("full_name", "cpr_number", "phone")
    search_fields = ("full_name", "cpr_number")


@admin.register(Prescription)
class PrescriptionAdmin(admin.ModelAdmin):
    list_display = ("id", "patient", "medication", "status", "refills_used", "refills_allowed", "next_refill_due")
    list_filter = ("status",)
    search_fields = ("patient__full_name",)
    raw_id_fields = ("patient",)


@admin.register(DeliveryOrder)
class DeliveryOrderAdmin(admin.ModelAdmin):
    list_display = ("id", "prescription", "pharmacy", "status", "created_at")
    list_filter = ("status", "pharmacy")


admin.site.register([Doctor, Pharmacy, Medication, ReminderLog])
admin.site.site_header = "RxPortal admin"
