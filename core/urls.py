from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('manage/', views.admin_dashboard, name='admin_dashboard'),
    path('dashboard/', views.patient_dashboard, name='patient_dashboard'),
    path('clinician/', views.clinician_dashboard, name='clinician_dashboard'),
    path('clinician/patient/<int:patient_id>/', views.clinician_patient, name='clinician_patient'),
    path('alert/<int:alert_id>/review/', views.review_alert, name='review_alert'),
]