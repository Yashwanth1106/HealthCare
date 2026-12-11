from django.urls import path

from . import views, views_features as vf

app_name = "appointments"

urlpatterns = [
    path("doctors/", views.doctor_list, name="doctor_list"),
    path("doctors/<int:pk>/", views.doctor_detail, name="doctor_detail"),
    path("doctors/<int:pk>/slots.json", views.slots_json, name="slots_json"),
    path("symptom-checker/", views.symptom_checker, name="symptom_checker"),
    path("book/<int:slot_id>/", views.book, name="book"),
    path("urgent/", views.urgent_book, name="urgent"),
    path("mine/", views.my_appointments, name="mine"),
    path("<int:pk>/", views.appointment_detail, name="detail"),
    path("<int:pk>/qr.png", views.qr_pass, name="qr"),
    path("<int:pk>/queue.json", views.queue_json, name="queue_json"),
    path("<int:pk>/cancel/", views.cancel, name="cancel"),
    path("<int:pk>/reschedule/", views.reschedule, name="reschedule"),
    path("<int:pk>/review/", views.review_create, name="review"),
    path("checkin/<uuid:token>/", views.checkin, name="checkin"),
    path("waitlist/<int:slot_id>/join/", views.waitlist_join, name="waitlist_join"),
    path("waitlist/<int:slot_id>/leave/", views.waitlist_leave, name="waitlist_leave"),
    path("records/", views.records_timeline, name="records"),
    path("records/summary.pdf", views.records_pdf, name="records_pdf"),
    path("doctor/", views.doctor_dashboard, name="doctor_dashboard"),
    path("doctor/analytics.json", views.doctor_analytics, name="doctor_analytics"),
    path("doctor/slots/", views.doctor_slots, name="doctor_slots"),
    path("doctor/slots/generate/", views.doctor_generate_slots, name="doctor_generate_slots"),
    path("doctor/slots/delete/", views.doctor_delete_slots, name="doctor_delete_slots"),
    path("doctor/leave/", views.doctor_leave, name="doctor_leave"),
    path("doctor/<int:pk>/complete/", views.complete, name="complete"),
    path("doctor/<int:pk>/no-show/", views.mark_no_show, name="no_show"),
    # bills, prescriptions and receipts
    path("<int:pk>/prescription.pdf", vf.prescription_pdf, name="prescription_pdf"),
    path("<int:pk>/bill.pdf", vf.bill_pdf, name="bill_pdf"),
    path("<int:pk>/receipt/", vf.receipt, name="receipt"),
    path("billing/", vf.billing, name="billing"),
    # patient health history, vitals and insights
    path("history/", vf.history, name="history"),
    path("history/<int:pk>/delete/", vf.history_delete, name="history_delete"),
    path("vitals/add/", vf.vitals_add, name="vitals_add"),
    path("insights/", vf.insights_page, name="insights"),
    # community camps (patient)
    path("camps/", vf.camps_page, name="camps"),
    # doctor: patient search, profile, prescription and bill per visit
    path("doctor/patients/", vf.patient_search, name="patient_search"),
    path("doctor/patients/<int:pk>/", vf.patient_profile, name="patient_profile"),
    path("doctor/<int:pk>/prescription/", vf.prescription_edit, name="prescription_edit"),
    path("doctor/<int:pk>/bill/", vf.bill_edit, name="bill_edit"),
    # CSC operator portal
    path("operator/", vf.operator_dashboard, name="operator_dashboard"),
    path("operator/<int:pk>/book/", vf.operator_book, name="operator_book"),
    path("operator/bookings/", vf.operator_booking_history, name="operator_bookings"),
    # admin: community demand and camp scheduling
    path("community/admin/", vf.community_admin, name="community_admin"),
]
