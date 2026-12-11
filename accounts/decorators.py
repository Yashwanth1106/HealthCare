from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import render


def role_required(*roles):
    """Login + role-based access control."""

    def decorator(view):
        @login_required
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            if request.user.effective_role not in roles:
                raise PermissionDenied
            return view(request, *args, **kwargs)

        return wrapper

    return decorator


patient_required = role_required("patient")
doctor_required = role_required("doctor")
admin_required = role_required("admin")
operator_required = role_required("operator")


def approved_doctor_required(view):
    """Doctor must be logged in AND verified by an admin (feature: doctor verification)."""

    @doctor_required
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        profile = getattr(request.user, "doctor_profile", None)
        if profile is None or profile.status != "approved":
            return render(request, "appointments/doctor_pending.html", {"profile": profile})
        request.doctor = profile
        return view(request, *args, **kwargs)

    return wrapper
