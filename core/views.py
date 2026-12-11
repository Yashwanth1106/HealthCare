from io import BytesIO

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count, F
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required
from accounts.models import User
from appointments.analytics import appointment_stats
from appointments.models import Appointment, DoctorProfile
from awareness.models import HealthArticle

from . import chatbot
from .models import AuditLog, Notification
from .utils import log_action, notify


def home(request):
    featured = (DoctorProfile.objects.filter(status=DoctorProfile.APPROVED)
                .select_related("user", "specialization")
                .annotate(avg=Avg("reviews__rating"))
                .order_by(F("avg").desc(nulls_last=True))[:3])
    return render(request, "core/home.html", {
        "featured": featured,
        "articles": HealthArticle.objects.filter(is_published=True)[:3],
        "doctor_count": DoctorProfile.objects.filter(status=DoctorProfile.APPROVED).count(),
    })


@login_required
def notifications(request):
    qs = Notification.objects.filter(user=request.user)
    items = list(qs[:50])
    qs.filter(is_read=False).update(is_read=True)
    return render(request, "core/notifications.html", {"items": items})


def emergency(request):
    return render(request, "core/emergency.html")


def chatbot_view(request):
    return JsonResponse(chatbot.answer(request.GET.get("q", "")))


# ------------------------------------------------------------------ admin area
@admin_required
def admin_dashboard(request):
    stats = appointment_stats(Appointment.objects.all())
    top_doctors = (DoctorProfile.objects.filter(status=DoctorProfile.APPROVED)
                   .annotate(n=Count("appointments")).select_related("user", "specialization").order_by("-n")[:5])
    return render(request, "core/admin_dashboard.html", {
        "stats": stats,
        "pending": DoctorProfile.objects.filter(status=DoctorProfile.PENDING).select_related("user", "specialization"),
        "n_patients": User.objects.filter(role=User.PATIENT, is_superuser=False).count(),
        "n_doctors": DoctorProfile.objects.filter(status=DoctorProfile.APPROVED).count(),
        "n_articles": HealthArticle.objects.count(),
        "top_doctors": top_doctors,
    })


@admin_required
def stats_json(request):
    return JsonResponse(appointment_stats(Appointment.objects.all()))


@admin_required
@require_POST
def doctor_review(request, pk, action):
    """Doctor verification workflow: approve or reject a pending doctor."""
    profile = get_object_or_404(DoctorProfile, pk=pk)
    if action not in ("approve", "reject"):
        raise Http404
    profile.status = DoctorProfile.APPROVED if action == "approve" else DoctorProfile.REJECTED
    profile.save(update_fields=["status"])
    log_action(request.user, action, profile, details=f"doctor={profile.user.username}")
    if action == "approve":
        notify(profile.user, "Your doctor profile has been verified. You can now create slots and receive bookings.",
               link=reverse("appointments:doctor_slots"), subject="Doctor profile approved")
    else:
        notify(profile.user, "Your doctor registration could not be verified. Please contact the administrator.",
               subject="Doctor profile rejected")
    messages.success(request, f"Doctor {action}d.")
    return redirect("core:admin_dashboard")


@admin_required
def user_list(request):
    role = request.GET.get("role", "")
    users = User.objects.all().order_by("-date_joined")
    if role in ("patient", "doctor", "admin"):
        users = users.filter(role=role)
    return render(request, "core/user_list.html", {"users": users[:300], "role": role})


@admin_required
@require_POST
def toggle_user(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user.pk == request.user.pk:
        messages.error(request, "You cannot deactivate your own account.")
    else:
        user.is_active = not user.is_active
        user.save(update_fields=["is_active"])
        log_action(request.user, "update", user, details=f"is_active={user.is_active}")
        messages.success(request, f"{user.username} is now {'active' if user.is_active else 'deactivated'}.")
    return redirect("core:user_list")


@admin_required
def audit_log(request):
    logs = AuditLog.objects.select_related("user")
    action = request.GET.get("action", "")
    username = request.GET.get("user", "").strip()
    if action:
        logs = logs.filter(action=action)
    if username:
        logs = logs.filter(user__username__icontains=username)
    actions = AuditLog.objects.values_list("action", flat=True).distinct()
    return render(request, "core/audit_log.html", {"logs": logs[:200], "actions": actions, "action": action, "username": username})


# ------------------------------------------------------------------ exports
def _dataset(kind):
    if kind == "appointments":
        headers = ["ID", "Patient", "Booked for", "Doctor", "Specialization", "Date", "Time", "Status", "Priority"]
        qs = Appointment.objects.select_related("patient", "dependent", "doctor__user", "doctor__specialization", "slot")
        rows = [[a.pk, a.patient.display_name, a.booked_for, a.doctor.name, a.doctor.specialization.name,
                 a.slot.date.strftime("%d-%m-%Y"), a.slot.start_time.strftime("%H:%M"), a.get_status_display(),
                 "Yes" if a.priority else "No"] for a in qs]
    elif kind == "doctors":
        headers = ["Name", "Specialization", "Experience (yrs)", "Fees", "Licence", "Status", "Avg rating"]
        qs = DoctorProfile.objects.select_related("user", "specialization").annotate(avg=Avg("reviews__rating"))
        rows = [[d.name, d.specialization.name, d.experience_years, str(d.fees), d.license_no,
                 d.get_status_display(), round(d.avg, 1) if d.avg else "-"] for d in qs]
    elif kind == "users":
        headers = ["Username", "Name", "Email", "Role", "Active", "Joined"]
        rows = [[u.username, u.display_name, u.email, u.effective_role, "Yes" if u.is_active else "No",
                 u.date_joined.strftime("%d-%m-%Y")] for u in User.objects.all()]
    else:
        raise Http404
    return headers, rows


@admin_required
def export(request, kind, fmt):
    headers, rows = _dataset(kind)
    log_action(request.user, "export", details=f"{kind}.{fmt} ({len(rows)} rows)")
    stamp = timezone.localtime().strftime("%Y%m%d")
    if fmt == "xlsx":
        from openpyxl import Workbook
        from openpyxl.styles import Font
        wb = Workbook()
        ws = wb.active
        ws.title = kind.capitalize()
        ws.append(headers)
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for row in rows:
            ws.append(row)
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(40, max(len(str(c.value or "")) for c in col) + 2)
        buffer = BytesIO()
        wb.save(buffer)
        response = HttpResponse(buffer.getvalue(),
                                content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    elif fmt == "pdf":
        from reportlab.lib import colors
        from reportlab.lib.pagesizes import A4, landscape
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=landscape(A4), title=f"{kind} report")
        styles = getSampleStyleSheet()
        data = [headers] + [[str(c) for c in r] for r in rows]
        table = Table(data, repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0d6efd")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f1f5f9")])]))
        doc.build([Paragraph(f"HealthCare - {kind.capitalize()} report", styles["Title"]),
                   Paragraph(f"Generated {timezone.localtime():%d %b %Y %H:%M}. Rows: {len(rows)}", styles["Normal"]),
                   Spacer(1, 10), table])
        response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    else:
        raise Http404
    response["Content-Disposition"] = f'attachment; filename="{kind}-{stamp}.{fmt}"'
    return response
