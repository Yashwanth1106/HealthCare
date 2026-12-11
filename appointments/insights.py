"""Longitudinal health insights: chart series, % change since the first reading and a trend flag.

Pure helper functions (no request/response code) so the same numbers feed the patient's
insights page and the doctor's history dashboard. These are general reference ranges for
awareness only, not a diagnosis."""
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from .models import Vitals

# A change smaller than this (in %) between the latest reading and the average of the
# earlier readings is reported as "stable".
STABLE_BAND = {"sys": 5.0, "dia": 5.0, "sugar": 10.0, "weight": 2.0}
LABELS = {"sys": "Systolic BP", "dia": "Diastolic BP", "sugar": "Blood sugar", "weight": "Weight"}
UNITS = {"sys": "mmHg", "dia": "mmHg", "sugar": "mg/dL", "weight": "kg"}


def vitals_for(patient, dependent=None, since=None):
    """Readings for one person (the patient themself or one family member), optionally from a start date."""
    qs = Vitals.objects.filter(patient=patient)
    qs = qs.filter(dependent=dependent) if dependent else qs.filter(dependent__isnull=True)
    if since:
        qs = qs.filter(recorded_on__gte=since)
    return list(qs.order_by("recorded_on", "created_at"))


def _num(value):
    return float(value) if isinstance(value, Decimal) else value


def _points(rows, field):
    """[(date, value)] for one metric; if there are several readings on a day the latest wins."""
    per_day = {}
    for row in rows:
        value = getattr(row, field)
        if value is not None:
            per_day[row.recorded_on] = _num(value)
    return sorted(per_day.items())


def bp_status(sys_value, dia_value):
    """Returns (label, css) using common adult reference bands."""
    if sys_value >= 140 or dia_value >= 90:
        return "High range", "danger"
    if sys_value >= 130 or dia_value >= 80:
        return "Slightly raised", "warning"
    if sys_value < 90 or dia_value < 60:
        return "Low range", "info"
    return "Normal range", "success"


def sugar_status(value, context):
    if value < 70:
        return "Low", "info"
    if context == Vitals.FASTING:
        if value >= 126:
            return "High range", "danger"
        if value >= 100:
            return "Slightly raised", "warning"
    else:
        if value >= 200:
            return "High range", "danger"
        if value >= 140:
            return "Slightly raised", "warning"
    return "Normal range", "success"


def _since_label(first_date, last_date):
    if (first_date.year, first_date.month) == (last_date.year, last_date.month):
        return f"{first_date:%d %b}"
    return f"{first_date:%b %Y}"


def metric_insight(points, key):
    """Compare the latest reading with the first one and flag the recent trend.

    points: [(date, value)] sorted by date. Returns None when there are fewer than 2 readings."""
    if len(points) < 2:
        return None
    first_date, first = points[0]
    last_date, last = points[-1]
    pct_since_first = ((last - first) / first * 100.0) if first else 0.0

    # recent trend: latest reading vs the average of up to 4 readings before it
    earlier = [v for _, v in points[-5:-1]]
    baseline = sum(earlier) / len(earlier)
    recent_pct = ((last - baseline) / baseline * 100.0) if baseline else 0.0
    band = STABLE_BAND[key]
    if recent_pct > band:
        trend, arrow, css = "rising", "↑", "warning"
    elif recent_pct < -band:
        trend, arrow, css = "falling", "↓", "info"
    else:
        trend, arrow, css = "stable", "→", "secondary"

    direction = "up" if pct_since_first > 0.5 else "down" if pct_since_first < -0.5 else "unchanged"
    name = LABELS[key]
    if direction == "unchanged":
        message = f"{name} is about the same as in {_since_label(first_date, last_date)}."
    else:
        message = f"{name} {direction} {abs(pct_since_first):.0f}% since {_since_label(first_date, last_date)}."
    return {
        "key": key, "label": name, "unit": UNITS[key], "latest": last, "latest_date": last_date,
        "first": first, "pct_since_first": round(pct_since_first, 1), "message": message,
        "trend": trend, "arrow": arrow, "trend_css": css, "readings": len(points),
    }


RANGES = [("7", "7 days", 7), ("30", "30 days", 30), ("90", "3 months", 90), ("365", "1 year", 365)]


def build_insights(patient, dependent=None, days=None):
    """Everything the templates need: chart data, summary cards and plain-language messages."""
    since = None
    if days:
        since = timezone.localdate() - timedelta(days=days)
    rows = vitals_for(patient, dependent, since)
    sys_pts, dia_pts = _points(rows, "systolic"), _points(rows, "diastolic")
    weight_pts = _points(rows, "weight")

    # blood sugar: compare like with like, so use the context (fasting / after meal) of the latest reading
    sugar_rows = [r for r in rows if r.sugar is not None]
    sugar_ctx = sugar_rows[-1].sugar_context if sugar_rows else Vitals.FASTING
    sugar_pts = _points([r for r in sugar_rows if r.sugar_context == sugar_ctx], "sugar")

    all_dates = sorted({d for pts in (sys_pts, dia_pts, sugar_pts, weight_pts) for d, _ in pts})

    def series(points):
        lookup = dict(points)
        return [lookup.get(d) for d in all_dates]

    cards = []
    sys_ins = metric_insight(sys_pts, "sys")
    dia_ins = metric_insight(dia_pts, "dia")
    sugar_ins = metric_insight(sugar_pts, "sugar")
    weight_ins = metric_insight(weight_pts, "weight")

    latest_bp = next(((r.systolic, r.diastolic) for r in reversed(rows) if r.systolic and r.diastolic), None)
    if latest_bp:
        label, css = bp_status(*latest_bp)
        cards.append({"title": "Blood pressure", "value": f"{latest_bp[0]}/{latest_bp[1]}", "unit": "mmHg",
                      "status": label, "status_css": css, "insight": sys_ins})
    if sugar_rows:
        last = sugar_rows[-1]
        label, css = sugar_status(last.sugar, last.sugar_context)
        cards.append({"title": f"Blood sugar ({last.get_sugar_context_display().lower()})", "value": str(last.sugar),
                      "unit": "mg/dL", "status": label, "status_css": css, "insight": sugar_ins})
    if weight_pts:
        cards.append({"title": "Weight", "value": f"{weight_pts[-1][1]:.1f}", "unit": "kg",
                      "status": "", "status_css": "secondary", "insight": weight_ins})

    messages = [i["message"] for i in (sys_ins, dia_ins, sugar_ins, weight_ins) if i]
    return {
        "has_data": bool(rows), "count": len(rows), "cards": cards, "messages": messages,
        "chart": {
            "labels": [f"{d:%d %b %y}" for d in all_dates],
            "systolic": series(sys_pts), "diastolic": series(dia_pts),
            "sugar": series(sugar_pts), "weight": series(weight_pts),
            "sugar_label": f"Blood sugar - {dict(Vitals.SUGAR_CHOICES)[sugar_ctx].lower()} (mg/dL)",
        },
        "rows": list(reversed(rows)),
    }
