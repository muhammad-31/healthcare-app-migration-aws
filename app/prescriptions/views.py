from django.contrib import messages
from django.core.cache import cache
from django.core.paginator import Paginator
from django.db import connection, transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .models import DeliveryOrder, Patient, Pharmacy, Prescription, ReminderLog
from .tasks import notify_pharmacy


def dashboard(request):
    stats = {
        "patients": Patient.objects.count(),
        "active_rx": Prescription.objects.filter(status=Prescription.Status.ACTIVE).count(),
        "open_orders": DeliveryOrder.objects.exclude(status=DeliveryOrder.Status.DELIVERED).count(),
        "reminders": ReminderLog.objects.count(),
    }
    recent_orders = DeliveryOrder.objects.select_related("prescription__patient", "pharmacy")[:10]
    return render(request, "prescriptions/dashboard.html", {"stats": stats, "orders": recent_orders})


def prescription_list(request):
    qs = Prescription.objects.select_related("patient", "doctor", "medication")
    q = request.GET.get("q", "").strip()
    if q:
        qs = qs.filter(patient__full_name__icontains=q)
    page = Paginator(qs, 25).get_page(request.GET.get("page"))
    return render(request, "prescriptions/list.html", {"page": page, "q": q})


def prescription_detail(request, pk):
    rx = get_object_or_404(Prescription.objects.select_related("patient", "doctor", "medication"), pk=pk)
    if request.method == "POST" and request.FILES.get("scan"):
        rx.scan = request.FILES["scan"]
        rx.save(update_fields=["scan"])
        messages.success(request, "Scan uploaded.")
        return redirect("prescription_detail", pk=rx.pk)
    return render(
        request,
        "prescriptions/detail.html",
        {"rx": rx, "pharmacies": Pharmacy.objects.all(), "orders": rx.orders.select_related("pharmacy")},
    )


@require_POST
def request_refill(request, pk):
    rx = get_object_or_404(Prescription, pk=pk)
    if not rx.can_refill():
        messages.error(request, "No refills left on this prescription.")
        return redirect("prescription_detail", pk=pk)
    pharmacy = get_object_or_404(Pharmacy, pk=request.POST.get("pharmacy"))
    with transaction.atomic():
        order = DeliveryOrder.objects.create(
            prescription=rx, pharmacy=pharmacy, delivery_address=rx.patient.address
        )
        rx.record_refill()
        # Queue the slow pharmacy call only after the DB commit succeeds.
        transaction.on_commit(lambda: notify_pharmacy.delay(order.pk))
    messages.success(request, f"Refill requested. Order #{order.pk} is queued for {pharmacy.name}.")
    return redirect("prescription_detail", pk=pk)


def healthz(request):
    """Health check for Nginx, load balancers and Kubernetes probes.
    Returns 200 only if the database and Redis both answer."""
    checks = {}
    try:
        with connection.cursor() as cur:
            cur.execute("SELECT 1")
        checks["database"] = "ok"
    except Exception as exc:  # noqa: BLE001
        checks["database"] = f"error: {exc.__class__.__name__}"
    try:
        cache.set("healthz", "ok", 5)
        checks["redis"] = "ok" if cache.get("healthz") == "ok" else "error"
    except Exception as exc:  # noqa: BLE001
        checks["redis"] = f"error: {exc.__class__.__name__}"
    healthy = all(v == "ok" for v in checks.values())
    return JsonResponse({"status": "ok" if healthy else "fail", **checks}, status=200 if healthy else 503)
