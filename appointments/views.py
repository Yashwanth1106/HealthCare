from collections import OrderedDict
from datetime import timedelta
from io import BytesIO
from xml.sax.saxutils import escape

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Avg, Count, F, Q
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import approved_doctor_required, patient_required
from accounts.models import Dependent, User
from core.utils import notify

from . import services
from .analytics import appointment_stats
from .forms import CompletionForm, LeaveForm, ReviewForm, SlotGenerationForm
from .models import (Appointment, Bill, DoctorProfile, MedicalRecord, Review,
                     Specialization, TimeSlot, Waitlist)
from .services import BookingError


# ------------------------------------------------------------------ helpers
def _visible_appointment(request, pk):
    """Appointment visible to its patient, its doctor or an admin."""
    appt = get_object_or_404(
        Appointment.objects.select_related("doctor__user", "doctor__specialization", "slot", "patient", "dependent"), pk=pk)
    user = request.user
    allowed = (user.is_admin_role or appt.patient_id == user.id or appt.doctor.user_id == user.id
               or appt.booked_by_operator_id == user.id)
    if not allowed:
        raise PermissionDenied
    return appt


def _upcoming_slots(doctor, days=7):
    now = timezone.localtime()
    qs = TimeSlot.objects.filter(
        doctor=doctor, date__gte=now.date(), date__lte=now.date() + timedelta(days=days),
        camp__isnull=True).order_by("date", "start_time")
    grouped = OrderedDict()
    for slot in qs:
        if slot.date == now.date() and slot.start_time <= now.time():
            continue
        grouped.setdefault(slot.date, []).append(slot)
    return grouped


def _free_slots(doctor, days=14):
    return [s for slots in _upcoming_slots(doctor, days).values() for s in slots
            if not s.is_booked and not s.is_blocked and not s.is_held]


# ------------------------------------------------------------------ doctor directory
@login_required
def doctor_list(request):
    doctors = (DoctorProfile.objects.filter(status=DoctorProfile.APPROVED)
               .select_related("user", "specialization")
               .annotate(avg=Avg("reviews__rating"), n_reviews=Count("reviews")))
    q = request.GET.get("q", "").strip()
    spec = request.GET.get("spec", "")
    sort = request.GET.get("sort", "rating")
    if q:
        doctors = doctors.filter(Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q)
                                 | Q(specialization__name__icontains=q) | Q(qualification__icontains=q))
    if spec:
        doctors = doctors.filter(specialization_id=spec)
    if sort == "fees":
        doctors = doctors.order_by("fees")
    elif sort == "experience":
        doctors = doctors.order_by("-experience_years")
    else:
        doctors = doctors.order_by(F("avg").desc(nulls_last=True), "-experience_years")
    return render(request, "appointments/doctor_list.html", {
        "doctors": doctors, "specializations": Specialization.objects.all(),
        "q": q, "spec": spec, "sort": sort})


@login_required
def doctor_detail(request, pk):
    doctor = get_object_or_404(DoctorProfile.objects.select_related("user", "specialization"),
                               pk=pk, status=DoctorProfile.APPROVED)
    my_waitlist = set()
    if request.user.is_authenticated:
        my_waitlist = set(Waitlist.objects.filter(patient=request.user, slot__doctor=doctor)
                          .values_list("slot_id", flat=True))
    return render(request, "appointments/doctor_detail.html", {
        "doctor": doctor, "grouped": _upcoming_slots(doctor, 7),
        "reviews": doctor.reviews.select_related("patient")[:10],
        "avg": doctor.avg_rating, "my_waitlist": my_waitlist, "now": timezone.now()})


@login_required
def slots_json(request, pk):
    """Events for the FullCalendar availability view."""
    doctor = get_object_or_404(DoctorProfile, pk=pk, status=DoctorProfile.APPROVED)
    start = (request.GET.get("start") or "")[:10]
    end = (request.GET.get("end") or "")[:10]
    qs = TimeSlot.objects.filter(doctor=doctor)
    if start and end:
        qs = qs.filter(date__gte=start, date__lte=end)
    else:
        today = timezone.localdate()
        qs = qs.filter(date__gte=today, date__lte=today + timedelta(days=30))
    mine = set(Appointment.objects.filter(patient=request.user, status=Appointment.BOOKED)
               .values_list("slot_id", flat=True)) if request.user.is_authenticated else set()
    events = []
    for s in qs:
        if s.is_blocked:
            title, color = "On leave", "#6c757d"
        elif s.is_booked:
            title, color = ("Your booking", "#0d6efd") if s.pk in mine else ("Booked", "#dc3545")
        else:
            title, color = "Free", "#198754"
        events.append({
            "id": s.pk, "title": title, "color": color,
            "start": f"{s.date.isoformat()}T{s.start_time.isoformat()}",
            "end": f"{s.date.isoformat()}T{s.end_time.isoformat()}",
            "url": reverse("appointments:book", args=[s.pk]) if title == "Free" else "",
        })
    return JsonResponse(events, safe=False)


# ------------------------------------------------------------------ symptom checker
def symptom_checker(request):
    results, emergency, text = [], False, ""
    if request.method == "POST":
        text = request.POST.get("symptoms", "")
        ranked, emergency = services.recommend_specializations(text)
        for item in ranked:
            item["doctors"] = (DoctorProfile.objects.filter(status=DoctorProfile.APPROVED, specialization=item["spec"])
                               .select_related("user").annotate(avg=Avg("reviews__rating"))
                               .order_by(F("avg").desc(nulls_last=True))[:3])
            results.append(item)
    return render(request, "appointments/symptom_checker.html", {
        "results": results, "emergency": emergency, "text": text, "searched": request.method == "POST"})


# ------------------------------------------------------------------ booking
@patient_required
def book(request, slot_id):
    slot = get_object_or_404(TimeSlot.objects.select_related("doctor__user", "doctor__specialization"), pk=slot_id)
    if request.method == "POST":
        dep_id = request.POST.get("for_whom") or ""
        dependent = get_object_or_404(Dependent, pk=dep_id, owner=request.user) if dep_id else None
        try:
            appt = services.book_slot(
                request.user, slot.pk, dependent=dependent,
                reason=request.POST.get("reason", ""), symptoms=request.POST.get("symptoms", ""))
        except BookingError as exc:
            messages.error(request, str(exc))
            return redirect("appointments:doctor_detail", pk=slot.doctor_id)
        messages.success(request, "Appointment booked. A confirmation email and QR pass are ready.")
        return redirect("appointments:detail", pk=appt.pk)
    return render(request, "appointments/book.html", {"slot": slot, "dependents": request.user.dependents.all()})


@patient_required
def urgent_book(request):
    """Emergency priority booking: earliest free slot, flagged as priority."""
    if request.method == "POST":
        if not request.POST.get("confirm"):
            messages.error(request, "Please confirm that this is urgent.")
            return redirect("appointments:urgent")
        doctor = specialization = None
        if request.POST.get("doctor"):
            doctor = get_object_or_404(DoctorProfile, pk=request.POST["doctor"], status=DoctorProfile.APPROVED)
        elif request.POST.get("specialization"):
            specialization = get_object_or_404(Specialization, pk=request.POST["specialization"])
        slot = services.find_urgent_slot(doctor=doctor, specialization=specialization)
        if not slot:
            messages.error(request, "No free slots found right now. Please call the hospital or use the emergency numbers.")
            return redirect("core:emergency")
        dep_id = request.POST.get("for_whom") or ""
        dependent = get_object_or_404(Dependent, pk=dep_id, owner=request.user) if dep_id else None
        try:
            appt = services.book_slot(request.user, slot.pk, dependent=dependent,
                                      reason=request.POST.get("reason", "Urgent"),
                                      symptoms=request.POST.get("symptoms", ""), priority=True)
        except BookingError as exc:
            messages.error(request, str(exc))
            return redirect("appointments:urgent")
        messages.success(request, "Priority appointment booked in the earliest available slot.")
        return redirect("appointments:detail", pk=appt.pk)
    return render(request, "appointments/urgent.html", {
        "specializations": Specialization.objects.all(),
        "doctors": DoctorProfile.objects.filter(status=DoctorProfile.APPROVED).select_related("user"),
        "dependents": request.user.dependents.all()})


@patient_required
def my_appointments(request):
    qs = (request.user.appointments
          .select_related("doctor__user", "doctor__specialization", "slot", "dependent", "review"))
    today = timezone.localdate()
    upcoming, past = [], []
    for appt in qs:
        (upcoming if appt.is_open else past).append(appt)
    for appt in upcoming:
        if appt.status == Appointment.BOOKED and appt.slot.date == today:
            appt.wait_minutes = services.estimated_wait_minutes(appt)
            appt.ahead = services.queue_ahead(appt)
    upcoming.sort(key=lambda a: (a.slot.date, a.slot.start_time))
    past.sort(key=lambda a: (a.slot.date, a.slot.start_time), reverse=True)
    return render(request, "appointments/my_appointments.html", {"upcoming": upcoming, "past": past, "today": today})


@login_required
def appointment_detail(request, pk):
    appt = _visible_appointment(request, pk)
    is_today = appt.slot.date == timezone.localdate() and appt.status == Appointment.BOOKED
    ctx = {"appt": appt, "is_today": is_today,
           "has_review": hasattr(appt, "review"), "has_record": hasattr(appt, "record")}
    if is_today:
        ctx["ahead"] = services.queue_ahead(appt)
        ctx["wait"] = services.estimated_wait_minutes(appt)
    return render(request, "appointments/appointment_detail.html", ctx)


@login_required
def qr_pass(request, pk):
    appt = _visible_appointment(request, pk)
    url = request.build_absolute_uri(reverse("appointments:checkin", args=[appt.token]))
    try:
        import qrcode
    except ImportError:
        return HttpResponse("Install the 'qrcode[pil]' package to enable QR passes.", status=501)
    image = qrcode.make(url)
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return HttpResponse(buffer.getvalue(), content_type="image/png")


@login_required
def queue_json(request, pk):
    """Live queue tracker polled by the appointment page."""
    appt = _visible_appointment(request, pk)
    return JsonResponse({
        "status": appt.get_status_display(),
        "ahead": services.queue_ahead(appt) if appt.status == Appointment.BOOKED else 0,
        "wait_minutes": services.estimated_wait_minutes(appt) if appt.status == Appointment.BOOKED else 0,
        "checked_in": appt.checked_in,
    })


@login_required
def checkin(request, token):
    """Opened by hospital staff / the doctor after scanning the patient's QR pass."""
    appt = get_object_or_404(Appointment.objects.select_related("doctor__user", "slot", "patient", "dependent"), token=token)
    user = request.user
    if not (user.is_admin_role or appt.doctor.user_id == user.id):
        raise PermissionDenied
    if request.method == "POST":
        if appt.status == Appointment.BOOKED:
            appt.checked_in = True
            appt.save(update_fields=["checked_in"])
            notify(appt.patient, "You are checked in. Please wait for your turn.", send_email=False)
            messages.success(request, "Patient checked in.")
        else:
            messages.error(request, "This appointment is not active.")
        return redirect("appointments:checkin", token=token)
    return render(request, "appointments/checkin.html", {"appt": appt})


@login_required
@require_POST
def cancel(request, pk):
    appt = _visible_appointment(request, pk)
    try:
        services.cancel_appointment(appt, actor=request.user)
        messages.success(request, "Appointment cancelled.")
    except BookingError as exc:
        messages.error(request, str(exc))
    if request.user.is_doctor:
        return redirect("appointments:doctor_dashboard")
    return redirect("appointments:mine")


@patient_required
def reschedule(request, pk):
    appt = get_object_or_404(Appointment.objects.select_related("doctor__user", "slot"), pk=pk, patient=request.user)
    if not appt.is_open:
        messages.error(request, "This appointment cannot be rescheduled.")
        return redirect("appointments:mine")
    if request.method == "POST":
        try:
            new = services.reschedule_appointment(appt, int(request.POST.get("slot", 0)))
        except (BookingError, ValueError, TimeSlot.DoesNotExist) as exc:
            messages.error(request, str(exc) if isinstance(exc, BookingError) else "Please choose a valid slot.")
            return redirect("appointments:reschedule", pk=pk)
        messages.success(request, "Appointment rescheduled.")
        return redirect("appointments:detail", pk=new.pk)
    return render(request, "appointments/reschedule.html", {"appt": appt, "slots": _free_slots(appt.doctor, 14)})


# ------------------------------------------------------------------ waitlist
@patient_required
@require_POST
def waitlist_join(request, slot_id):
    slot = get_object_or_404(TimeSlot, pk=slot_id)
    if not slot.is_booked:
        messages.info(request, "That slot is free now. You can book it directly.")
    else:
        _, created = Waitlist.objects.get_or_create(patient=request.user, slot=slot)
        messages.success(request, "You are on the waitlist. We will notify you if the slot opens up."
                         if created else "You are already on the waitlist for this slot.")
    return redirect("appointments:doctor_detail", pk=slot.doctor_id)


@patient_required
@require_POST
def waitlist_leave(request, slot_id):
    slot = get_object_or_404(TimeSlot, pk=slot_id)
    Waitlist.objects.filter(patient=request.user, slot=slot).delete()
    messages.info(request, "Removed from the waitlist.")
    return redirect("appointments:doctor_detail", pk=slot.doctor_id)


# ------------------------------------------------------------------ reviews
@patient_required
def review_create(request, pk):
    appt = get_object_or_404(Appointment, pk=pk, patient=request.user, status=Appointment.COMPLETED)
    if hasattr(appt, "review"):
        messages.info(request, "You have already rated this visit.")
        return redirect("appointments:detail", pk=pk)
    form = ReviewForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        review = form.save(commit=False)
        review.appointment, review.patient, review.doctor = appt, request.user, appt.doctor
        review.save()
        messages.success(request, "Thank you for your feedback.")
        return redirect("appointments:detail", pk=pk)
    return render(request, "appointments/review_form.html", {"form": form, "appt": appt})


# ------------------------------------------------------------------ health records
@patient_required
def records_timeline(request):
    records = (MedicalRecord.objects.filter(appointment__patient=request.user)
               .select_related("appointment__doctor__user", "appointment__doctor__specialization",
                               "appointment__slot", "appointment__dependent")
               .order_by("-appointment__slot__date", "-appointment__slot__start_time"))
    return render(request, "appointments/records.html", {"records": records})


@patient_required
def records_pdf(request):
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    records = (MedicalRecord.objects.filter(appointment__patient=request.user)
               .select_related("appointment__doctor__user", "appointment__slot", "appointment__dependent")
               .order_by("-appointment__slot__date"))
    buffer = BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=A4, title="Health record summary")
    styles = getSampleStyleSheet()
    user = request.user
    story = [Paragraph("HealthCare - Health Record Summary", styles["Title"]),
             Paragraph(f"Patient: {escape(user.display_name)} | Age: {user.age or '-'} | Blood group: {user.blood_group or '-'}", styles["Normal"]),
             Paragraph(f"Generated on {timezone.localtime():%d %b %Y}", styles["Normal"]),
             Spacer(1, 14)]
    data = [["Date", "Doctor", "For", "Diagnosis", "Prescription"]]
    cell = styles["BodyText"]
    for rec in records:
        appt = rec.appointment
        data.append([
            f"{appt.slot.date:%d %b %Y}", Paragraph(escape(appt.doctor.name), cell), Paragraph(escape(appt.booked_for), cell),
            Paragraph(escape(rec.diagnosis or "-"), cell),
            Paragraph(escape(rec.prescription or "-").replace("\n", "<br/>"), cell)])
    if len(data) == 1:
        story.append(Paragraph("No completed visits yet.", styles["Normal"]))
    else:
        table = Table(data, colWidths=[62, 90, 70, 110, 150], repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0d6efd")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.grey), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("FONTSIZE", (0, 0), (-1, -1), 8)]))
        story.append(table)
    story.append(Spacer(1, 14))
    story.append(Paragraph("This summary is generated from your visit records and is not a substitute for medical advice.", styles["Italic"]))
    doc.build(story)
    response = HttpResponse(buffer.getvalue(), content_type="application/pdf")
    response["Content-Disposition"] = 'attachment; filename="health-record-summary.pdf"'
    return response


# ------------------------------------------------------------------ doctor area
@approved_doctor_required
def doctor_dashboard(request):
    doctor = request.doctor
    today = timezone.localdate()
    base = (Appointment.objects.filter(doctor=doctor).select_related("patient", "dependent", "slot"))
    todays = base.filter(slot__date=today, status=Appointment.BOOKED).order_by("-priority", "slot__start_time")
    upcoming = base.filter(slot__date__gt=today, slot__date__lte=today + timedelta(days=7),
                           status__in=[Appointment.BOOKED, Appointment.NEEDS_RESCHEDULE]).order_by("slot__date", "slot__start_time")
    stats = appointment_stats(Appointment.objects.filter(doctor=doctor))
    return render(request, "appointments/doctor_dashboard.html", {
        "doctor": doctor, "todays": todays, "upcoming": upcoming, "stats": stats, "avg": doctor.avg_rating,
        "review_count": doctor.reviews.count(),
        "patients_count": User.objects.filter(appointments__doctor=doctor).distinct().count()})


@approved_doctor_required
def doctor_analytics(request):
    return JsonResponse(appointment_stats(Appointment.objects.filter(doctor=request.doctor)))


@approved_doctor_required
def doctor_slots(request):
    doctor = request.doctor
    today = timezone.localdate()
    slots = (TimeSlot.objects.filter(doctor=doctor, date__gte=today, date__lte=today + timedelta(days=14))
             .prefetch_related("appointments").order_by("date", "start_time"))
    initial = {"start_date": today, "end_date": today + timedelta(days=6), "minutes": doctor.consult_minutes}
    return render(request, "appointments/doctor_slots.html", {
        "doctor": doctor, "slot_form": SlotGenerationForm(initial=initial), "leave_form": LeaveForm(),
        "slots": slots, "leaves": doctor.leaves.all()[:10]})


@approved_doctor_required
@require_POST
def doctor_generate_slots(request):
    form = SlotGenerationForm(request.POST)
    if form.is_valid():
        d = form.cleaned_data
        created = services.generate_slots(request.doctor, d["start_date"], d["end_date"], d["start_time"],
                                          d["end_time"], d["minutes"], d["skip_weekends"])
        messages.success(request, f"{created} new slots created.")
    else:
        for err in form.errors.values():
            messages.error(request, " ".join(err))
    return redirect("appointments:doctor_slots")


@approved_doctor_required
@require_POST
def doctor_delete_slots(request):
    ids = request.POST.getlist("slot_ids")
    deleted = TimeSlot.objects.filter(pk__in=ids, doctor=request.doctor, is_booked=False).exclude(
        appointments__isnull=False).delete()[0]
    messages.info(request, f"{deleted} free slots removed. Booked slots cannot be removed.")
    return redirect("appointments:doctor_slots")


@approved_doctor_required
@require_POST
def doctor_leave(request):
    form = LeaveForm(request.POST)
    if form.is_valid():
        leave, affected = services.apply_leave(request.doctor, form.cleaned_data["start_date"],
                                               form.cleaned_data["end_date"], form.cleaned_data["reason"])
        messages.success(request, f"Leave saved. {affected} patient(s) were notified to reschedule.")
    else:
        for err in form.errors.values():
            messages.error(request, " ".join(err))
    return redirect("appointments:doctor_slots")


def _save_bill(appt, data):
    """Create or update the bill for a visit: consultation fee (doctor profile or camp fee) plus extras."""
    camp = appt.slot.camp
    bill, _ = Bill.objects.get_or_create(
        appointment=appt, defaults={"consultation_fee": camp.fee if camp else appt.doctor.fees})
    bill.extra_description = data.get("extra_description") or ""
    bill.extra_amount = data.get("extra_amount") or 0
    paid = bool(data.get("mark_paid"))
    bill.is_paid = paid
    bill.payment_mode = data.get("payment_mode") if paid else ""
    if paid and not bill.paid_at:
        bill.paid_at = timezone.now()
    bill.save()
    return bill


@approved_doctor_required
def complete(request, pk):
    appt = get_object_or_404(Appointment.objects.select_related("patient", "slot", "dependent"),
                             pk=pk, doctor=request.doctor)
    if appt.status not in (Appointment.BOOKED, Appointment.COMPLETED):
        messages.error(request, "This appointment cannot be completed.")
        return redirect("appointments:doctor_dashboard")
    record = getattr(appt, "record", None)
    form = CompletionForm(request.POST or None, request.FILES or None, instance=record, doctor=request.doctor)
    if request.method == "POST" and form.is_valid():
        rec = form.save(commit=False)
        rec.appointment = appt
        rec.save()
        _save_bill(appt, form.cleaned_data)
        appt.status = Appointment.COMPLETED
        appt.save(update_fields=["status"])
        notify(appt.patient, f"Your visit with {request.doctor.name} is complete. Notes are in Health Records.",
               link=reverse("appointments:records"), send_email=False)
        slot = form.cleaned_data.get("follow_up_slot")
        if slot:
            try:
                services.book_slot(appt.patient, slot.pk, dependent=appt.dependent,
                                   reason=f"Follow-up of visit on {appt.slot.date:%d %b}", is_followup=True)
                messages.success(request, "Follow-up appointment booked for the patient.")
            except BookingError as exc:
                messages.warning(request, f"Visit saved, but the follow-up could not be booked: {exc}")
        messages.success(request, "Visit completed and record saved.")
        return redirect("appointments:doctor_dashboard")
    return render(request, "appointments/complete.html", {"form": form, "appt": appt})


@approved_doctor_required
@require_POST
def mark_no_show(request, pk):
    appt = get_object_or_404(Appointment.objects.select_related("slot"), pk=pk, doctor=request.doctor)
    if appt.status == Appointment.BOOKED and appt.slot.date <= timezone.localdate():
        appt.status = Appointment.NO_SHOW
        appt.save(update_fields=["status"])
        User.objects.filter(pk=appt.patient_id).update(no_show_count=F("no_show_count") + 1)
        messages.info(request, "Marked as no-show. Extra reminders will be sent to this patient in future.")
    else:
        messages.error(request, "Only today's or past booked appointments can be marked as no-show.")
    return redirect("appointments:doctor_dashboard")
