from awareness.data import daily_tip, seasonal_alert


def site_globals(request):
    """Values available in every template: daily tip, seasonal alert, unread count."""
    ctx = {"daily_tip": daily_tip(), "seasonal_alert": seasonal_alert(), "unread_count": 0}
    user = getattr(request, "user", None)
    if user is not None and user.is_authenticated:
        ctx["unread_count"] = user.notifications.filter(is_read=False).count()
    return ctx
