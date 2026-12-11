from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.home, name="home"),
    path("notifications/", views.notifications, name="notifications"),
    path("emergency/", views.emergency, name="emergency"),
    path("chatbot/", views.chatbot_view, name="chatbot"),
    path("manage/", views.admin_dashboard, name="admin_dashboard"),
    path("manage/stats.json", views.stats_json, name="stats_json"),
    path("manage/doctors/<int:pk>/<str:action>/", views.doctor_review, name="doctor_review"),
    path("manage/users/", views.user_list, name="user_list"),
    path("manage/users/<int:pk>/toggle/", views.toggle_user, name="toggle_user"),
    path("manage/audit/", views.audit_log, name="audit_log"),
    path("manage/export/<str:kind>/<str:fmt>/", views.export, name="export"),
]
