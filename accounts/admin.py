from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Dependent, User


@admin.register(User)
class CustomUserAdmin(UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ("HealthCare", {"fields": ("role", "phone", "age", "gender", "blood_group", "address", "interests", "no_show_count", "share_visit_history", "created_by_operator")}),
    )
    list_display = ("username", "email", "role", "is_active", "no_show_count")
    list_filter = ("role", "is_active")


admin.site.register(Dependent)
