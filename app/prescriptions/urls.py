from django.urls import path

from . import views

urlpatterns = [
    path("", views.dashboard, name="dashboard"),
    path("prescriptions/", views.prescription_list, name="prescription_list"),
    path("prescriptions/<int:pk>/", views.prescription_detail, name="prescription_detail"),
    path("prescriptions/<int:pk>/refill/", views.request_refill, name="request_refill"),
    path("healthz", views.healthz, name="healthz"),
]
