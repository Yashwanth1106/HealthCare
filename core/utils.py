from django.conf import settings
from django.core.mail import send_mail

from .middleware import get_current_ip
from .models import AuditLog, Notification


def notify(user, message, link="", subject="HealthCare", send_email=True):
    """Create an in-app notification and (optionally) email the user."""
    Notification.objects.create(user=user, message=message[:300], link=link)
    if send_email and getattr(user, "email", ""):
        body = message
        if link:
            body += f"\n\nOpen: {settings.SITE_URL}{link}"
        send_mail(subject, body, settings.DEFAULT_FROM_EMAIL, [user.email], fail_silently=True)


def log_action(user, action, instance=None, details=""):
    """Write an entry to the audit log."""
    AuditLog.objects.create(
        user=user if getattr(user, "is_authenticated", False) else None,
        action=action,
        model_name=instance.__class__.__name__ if instance is not None else "",
        object_repr=str(instance)[:200] if instance is not None else "",
        details=details,
        ip=get_current_ip(),
    )
