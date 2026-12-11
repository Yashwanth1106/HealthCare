from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", auth_views.LoginView.as_view(template_name="accounts/login.html"), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("register/", views.register_patient, name="register"),
    path("register/doctor/", views.register_doctor, name="register_doctor"),
    path("profile/", views.profile, name="profile"),
    path("family/add/", views.dependent_add, name="dependent_add"),
    path("family/<int:pk>/delete/", views.dependent_delete, name="dependent_delete"),
]
