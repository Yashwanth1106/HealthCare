"""Audit-log signal handlers (feature: audit log)."""
from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.db.models.signals import post_delete, post_save

from .middleware import get_current_ip, get_current_user
from .models import AuditLog
from .utils import log_action


def _safe_log(user, action, instance):
    try:
        log_action(user, action, instance)
    except Exception:  # never let auditing break a request
        pass


def audit_save(sender, instance, created, **kwargs):
    update_fields = kwargs.get("update_fields")
    if update_fields and set(update_fields) <= {"last_login"}:
        return
    if kwargs.get("raw"):
        return
    _safe_log(get_current_user(), "create" if created else "update", instance)


def audit_delete(sender, instance, **kwargs):
    _safe_log(get_current_user(), "delete", instance)


def on_login(sender, request, user, **kwargs):
    try:
        AuditLog.objects.create(user=user, action="login", model_name="User",
                                object_repr=user.get_username(), ip=request.META.get("REMOTE_ADDR"))
    except Exception:
        pass


def on_logout(sender, request, user, **kwargs):
    if user is None:
        return
    try:
        AuditLog.objects.create(user=user, action="logout", model_name="User",
                                object_repr=user.get_username(), ip=request.META.get("REMOTE_ADDR"))
    except Exception:
        pass


def on_login_failed(sender, credentials, request=None, **kwargs):
    try:
        AuditLog.objects.create(action="login_failed", model_name="User",
                                details=f"username={credentials.get('username', '')}",
                                ip=get_current_ip() or (request.META.get("REMOTE_ADDR") if request else None))
    except Exception:
        pass


def _connect():
    from accounts.models import Dependent, User
    from appointments.models import Appointment, DoctorLeave, DoctorProfile, MedicalRecord, Review
    from awareness.models import HealthArticle, HealthCamp, HealthEvent, Myth

    for model in (User, Dependent, Appointment, DoctorProfile, DoctorLeave, MedicalRecord, Review,
                  HealthArticle, HealthCamp, HealthEvent, Myth):
        post_save.connect(audit_save, sender=model, dispatch_uid=f"audit_save_{model.__name__}")
        post_delete.connect(audit_delete, sender=model, dispatch_uid=f"audit_delete_{model.__name__}")

    user_logged_in.connect(on_login, dispatch_uid="audit_login")
    user_logged_out.connect(on_logout, dispatch_uid="audit_logout")
    user_login_failed.connect(on_login_failed, dispatch_uid="audit_login_failed")


_connect()
