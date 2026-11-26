"""Fill the database with FAKE data. No real patient data is ever used."""
import random
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from faker import Faker

from prescriptions.models import Doctor, Medication, Patient, Pharmacy, Prescription

AREAS = ["Manama", "Muharraq", "Riffa", "Isa Town", "Hamad Town", "Seef", "Juffair", "Sitra"]
MEDS = [
    ("Metformin", "500 mg", "tablet"), ("Atorvastatin", "20 mg", "tablet"),
    ("Amlodipine", "5 mg", "tablet"), ("Salbutamol", "100 mcg", "inhaler"),
    ("Levothyroxine", "50 mcg", "tablet"), ("Omeprazole", "20 mg", "capsule"),
    ("Insulin glargine", "100 U/ml", "pen"), ("Losartan", "50 mg", "tablet"),
    ("Paracetamol", "120 mg/5 ml", "syrup"), ("Sitagliptin", "100 mg", "tablet"),
]
SPECIALTIES = ["Family medicine", "Endocrinology", "Cardiology", "Pulmonology", "Paediatrics"]


class Command(BaseCommand):
    help = "Create fake patients, doctors, pharmacies and prescriptions."

    def add_arguments(self, parser):
        parser.add_argument("--patients", type=int, default=200)

    @transaction.atomic
    def handle(self, *args, **opts):
        if Patient.objects.exists():
            self.stdout.write("Data already present, skipping (safe to re-run).")
            return
        fake = Faker()
        Faker.seed(42)
        random.seed(42)

        meds = [Medication.objects.create(name=n, strength=s, form=f) for n, s, f in MEDS]
        doctors = [
            Doctor.objects.create(full_name=fake.name(), license_number=f"BH-{1000 + i}",
                                  specialty=random.choice(SPECIALTIES))
            for i in range(15)
        ]
        for i, area in enumerate(AREAS):
            Pharmacy.objects.create(name=f"{fake.last_name()} Pharmacy", area=area, phone=f"+973 17{i:02d} 0000")

        today = timezone.localdate()
        for i in range(opts["patients"]):
            p = Patient.objects.create(
                full_name=fake.name(),
                cpr_number=f"{900000000 + i}",
                phone=f"+973 3{random.randint(1000000, 9999999)}",
                date_of_birth=fake.date_of_birth(minimum_age=5, maximum_age=90),
                address=f"Block {random.randint(100, 999)}, {random.choice(AREAS)}",
            )
            for _ in range(random.randint(1, 3)):
                med = random.choice(meds)
                Prescription.objects.create(
                    patient=p, doctor=random.choice(doctors), medication=med,
                    dosage=random.choice(["1 daily", "2 daily", "1 at night", "as needed"]),
                    quantity=random.choice([30, 60, 90]),
                    refills_allowed=random.randint(1, 5),
                    issued_at=timezone.now() - timedelta(days=random.randint(0, 60)),
                    next_refill_due=today + timedelta(days=random.randint(-5, 30)),
                )
        self.stdout.write(self.style.SUCCESS(
            f"Created {Patient.objects.count()} patients, {Prescription.objects.count()} prescriptions."
        ))
