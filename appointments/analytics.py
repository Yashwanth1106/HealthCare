"""Chart data for doctor and admin dashboards."""
from datetime import timedelta

from django.db.models import Count
from django.db.models.functions import ExtractHour
from django.utils import timezone

from .models import Appointment


def appointment_stats(qs, days=14):
    today = timezone.localdate()
    start = today - timedelta(days=days - 1)
    per_day = {row["slot__date"]: row["c"] for row in
               qs.filter(slot__date__gte=start, slot__date__lte=today + timedelta(days=days))
               .values("slot__date").annotate(c=Count("id"))}
    labels, counts = [], []
    for i in range(days * 2 - 1):
        d = start + timedelta(days=i)
        labels.append(d.strftime("%d %b"))
        counts.append(per_day.get(d, 0))

    by_hour = {row["h"]: row["c"] for row in
               qs.annotate(h=ExtractHour("slot__start_time")).values("h").annotate(c=Count("id"))}
    hours = list(range(7, 21))
    hour_counts = [by_hour.get(h, 0) for h in hours]

    status = {row["status"]: row["c"] for row in qs.values("status").annotate(c=Count("id"))}
    done = status.get(Appointment.COMPLETED, 0) + status.get(Appointment.NO_SHOW, 0)
    no_show_rate = round(100 * status.get(Appointment.NO_SHOW, 0) / done, 1) if done else 0
    return {
        "days": {"labels": labels, "counts": counts},
        "hours": {"labels": [f"{h}:00" for h in hours], "counts": hour_counts},
        "status": status,
        "total": sum(status.values()),
        "no_show_rate": no_show_rate,
    }
