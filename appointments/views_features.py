"""Views for: bills and prescriptions, health history, vitals and insights, doctor patient profile,
community camps, and the CSC operator portal."""
from datetime import timedelta

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.forms import modelformset_factory
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.decorators import admin_required, approved_doctor_required, operator_required, patient_required
from accounts.models import User
from core.utils import log_action

from . import community, insights, pdfs, services
from .forms import HistoryEntryForm, VitalsForm
from .models import (Appointment, Bill, CampRequest, Cluster, DoctorProfile, HistoryEntry, MedicalRecord,
                     PrescriptionItem, SpecialistCamp, Specialization, TimeSlot, Vitals)
from .services import BookingError
from .views import _visible_appointment


# ------------------------------------------------------------------ bills and prescriptions
def _pdf_response(content, filename):
    response = HttpResponse(content, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@login_required
def prescription_pdf(request, pk):
    appt = _visible_appointment(request, pk)
    record = getattr(appt, "record", None)
    if record is None:
        raise PermissionDenied
    return _pdf_response(pdfs.prescription_pdf(appt), f"prescription-{appt.pk}.pdf")


@login_required
def bill_pdf(request, pk):
    appt = _visible_appointment(request, pk)
    if not hasattr(appt, "bill"):
        raise PermissionDenied
    return _pdf_response(pdfs.bill_pdf(appt), f"bill-{appt.pk}.pdf")


@login_required
def receipt(request, pk):
    """Printable booking confirmation for operator-booked (or any) appointments."""
    appt = _visible_appointment(request, pk)
    return render(request, "community/receipt.html", {"appt": appt})


@patient_required
def billing(request):
    appts = (Appointment.objects.filter(patient=request.user)
             .select_related("doctor__user", "doctor__specialization", "slot", "dependent", "record", "bill")
             .order_by("-slot__date", "-slot__start_time"))
    return render(request, "appointments/billing.html", {"appts": appts})


# ------------------------------------------------------------------ health history and vitals (patient)
@patient_required
def history(request):
    if request.method == "POST":
        form = HistoryEntryForm(request.POST)
        if form.is_valid():
            entry = form.save(commit=False)
            entry.patient = request.user
            entry.save()
            messages.success(request, "Added to your medical history.")
            return redirect("appointments:history")
        messages.error(request, "Please check the details.")
    else:
        form = HistoryEntryForm()
    entries = HistoryEntry.objects.filter(patient=request.user)
    groups = [(label, [e for e in entries if e.kind == kind]) for kind, label in HistoryEntry.KIND_CHOICES]
    return render(request, "appointments/history.html", {"form": form, "groups": groups})


@patient_required
@require_POST
def history_delete(request, pk):
    get_object_or_404(HistoryEntry, pk=pk, patient=request.user).delete()
    messages.info(request, "Entry removed.")
    return redirect("appointments:history")


@patient_required
def vitals_add(request):
    if request.method == "POST":
        form = VitalsForm(request.POST, require_any=True)
        if form.is_valid():
            v = form.save(commit=False)
            v.patient, v.recorded_by, v.recorded_on = request.user, request.user, form.cleaned_data["recorded_on"]
            v.save()
            messages.success(request, "Reading saved.")
            return redirect("appointments:insights")
    else:
        form = VitalsForm(initial={"recorded_on": timezone.localdate()}, require_any=True)
    return render(request, "appointments/vitals_form.html", {"form": form, "title": "Add a health reading"})


RANGE_DAYS = {"7": 7, "30": 30, "90": 90, "365": 365}


@patient_required
def insights_page(request):
    key = request.GET.get("range", "30")
    if key not in RANGE_DAYS:
        key = "30"
    data = insights.build_insights(request.user, days=RANGE_DAYS[key])
    return render(request, "appointments/insights.html", {"data": data, "range_key": key, "ranges": insights.RANGES})


# ------------------------------------------------------------------ doctor: patients and history
def _doctor_patients(doctor):
    return User.objects.filter(appointments__doctor=doctor).distinct()


def _has_care_relationship(doctor, user):
    return Appointment.objects.filter(doctor=doctor, patient=user).exists()


@approved_doctor_required
def patient_search(request):
    q = request.GET.get("q", "").strip()
    patients = _doctor_patients(request.doctor)
    if q:
        patients = patients.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q)
                                   | Q(username__icontains=q) | Q(phone__icontains=q))
    patients = patients.order_by("first_name", "last_name")[:100]
    return render(request, "appointments/patient_search.html", {"patients": patients, "q": q})


@approved_doctor_required
def patient_profile(request, pk):
    patient = get_object_or_404(User, pk=pk, role=User.PATIENT)
    doctor = request.doctor
    if not _has_care_relationship(doctor, patient):
        raise PermissionDenied  # only doctors with a booking for this patient may view the profile

    if request.method == "POST":
        vform = VitalsForm(request.POST, require_any=True)
        if vform.is_valid():
            v = vform.save(commit=False)
            v.patient, v.recorded_by, v.by_doctor = patient, request.user, True
            v.recorded_on = vform.cleaned_data["recorded_on"]
            v.save()
            messages.success(request, "Reading added to the patient's history.")
            return redirect("appointments:patient_profile", pk=pk)
    else:
        vform = VitalsForm(initial={"recorded_on": timezone.localdate()}, require_any=True)

    days = RANGE_DAYS.get(request.GET.get("range", "365"), 365)
    data = insights.build_insights(patient, days=days)

    allergies = HistoryEntry.objects.filter(patient=patient, kind=HistoryEntry.ALLERGY, shared_with_doctors=True)
    shared_history = HistoryEntry.objects.filter(patient=patient, shared_with_doctors=True).exclude(kind=HistoryEntry.ALLERGY)

    own_visits = (Appointment.objects.filter(patient=patient, doctor=doctor)
                  .select_related("slot", "record", "doctor__user", "doctor__specialization", "dependent")
                  .prefetch_related("record__items").order_by("-slot__date", "-slot__start_time"))
    other_visits = []
    if patient.share_visit_history:
        other_visits = (Appointment.objects.filter(patient=patient, status=Appointment.COMPLETED)
                        .exclude(doctor=doctor).select_related("slot", "record", "doctor__user", "doctor__specialization")
                        .prefetch_related("record__items").order_by("-slot__date", "-slot__start_time"))

    timeline = [(a.slot.date, "visit", a) for a in own_visits] + [(a.slot.date, "visit", a) for a in other_visits]
    timeline += [(v.recorded_on, "vitals", v) for v in Vitals.objects.filter(patient=patient).order_by("-recorded_on")[:20]]
    timeline.sort(key=lambda t: t[0], reverse=True)

    return render(request, "appointments/patient_profile.html", {
        "patient": patient, "allergies": allergies, "shared_history": shared_history,
        "own_visits": own_visits, "other_visits": other_visits, "timeline": timeline[:40],
        "data": data, "doctor": doctor, "vform": vform, "range_key": request.GET.get("range", "365"), "ranges": insights.RANGES,
    })


class PrescriptionItemForm(forms.ModelForm):
    class Meta:
        model = PrescriptionItem
        fields = ("medicine", "dosage", "frequency", "duration")


@approved_doctor_required
def prescription_edit(request, pk):
    appt = get_object_or_404(Appointment.objects.select_related("patient", "slot", "dependent", "doctor__user"),
                             pk=pk, doctor=request.doctor)
    if appt.status not in (Appointment.BOOKED, Appointment.COMPLETED):
        messages.error(request, "Prescriptions can only be written for booked or completed visits.")
        return redirect("appointments:doctor_dashboard")
    record, _ = MedicalRecord.objects.get_or_create(appointment=appt)
    Formset = modelformset_factory(PrescriptionItem, form=PrescriptionItemForm, extra=3, can_delete=True)
    if request.method == "POST":
        formset = Formset(request.POST, queryset=PrescriptionItem.objects.filter(record=record))
        instructions = request.POST.get("instructions", "")
        if formset.is_valid():
            for form in formset.forms:
                if not form.cleaned_data or form.cleaned_data.get("DELETE"):
                    if form.instance.pk and form.cleaned_data.get("DELETE"):
                        form.instance.delete()
                    continue
                if form.cleaned_data.get("medicine"):
                    item = form.save(commit=False)
                    item.record = record
                    item.save()
            record.notes = instructions
            record.save(update_fields=["notes"])
            messages.success(request, "Prescription saved.")
            return redirect("appointments:prescription_edit", pk=pk)
    else:
        formset = Formset(queryset=PrescriptionItem.objects.filter(record=record))
    return render(request, "appointments/prescription_form.html", {
        "appt": appt, "record": record, "formset": formset})


@approved_doctor_required
def bill_edit(request, pk):
    """Consultation bill for one appointment: fee from the doctor profile or camp, plus extras."""
    appt = get_object_or_404(Appointment.objects.select_related("slot__camp", "patient", "doctor__user"),
                             pk=pk, doctor=request.doctor)
    camp = appt.slot.camp
    default_fee = camp.fee if camp else appt.doctor.fees
    bill, _ = Bill.objects.get_or_create(appointment=appt, defaults={"consultation_fee": default_fee})
    if request.method == "POST":
        try:
            extra = float(request.POST.get("extra_amount") or 0)
        except ValueError:
            extra = -1
        mode = request.POST.get("payment_mode", "")
        paid = bool(request.POST.get("mark_paid"))
        if extra < 0:
            messages.error(request, "Enter a valid extra amount.")
        elif paid and not mode:
            messages.error(request, "Choose how the payment was received.")
        else:
            bill.extra_description = request.POST.get("extra_description", "")[:200]
            bill.extra_amount = extra
            bill.is_paid = paid
            bill.payment_mode = mode if paid else ""
            if paid and not bill.paid_at:
                bill.paid_at = timezone.now()
            bill.save()
            messages.success(request, "Bill saved.")
            return redirect("appointments:bill_edit", pk=pk)
    return render(request, "appointments/bill_form.html", {"appt": appt, "bill": bill, "modes": Bill.MODE_CHOICES})


# ------------------------------------------------------------------ community (patient)
@patient_required
def camps_page(request):
    user = request.user
    my_cluster = user.cluster
    if request.method == "POST":
        spec = get_object_or_404(Specialization, pk=request.POST.get("specialization", 0))
        cluster = get_object_or_404(Cluster, pk=request.POST.get("cluster", 0), is_active=True)
        if user.cluster_id is None:
            user.cluster = cluster
            user.save(update_fields=["cluster"])
        _, created = community.add_request(user, cluster, spec)
        messages.success(request, f"Request recorded for {spec.name} in {cluster.name}." if created
                         else "You have already requested this specialist.")
        return redirect("appointments:camps")
    today = timezone.localdate()
    camps = (SpecialistCamp.objects.filter(status=SpecialistCamp.SCHEDULED, date__gte=today)
             .select_related("doctor__user", "doctor__specialization", "cluster").order_by("date", "start_time"))
    if my_cluster:
        camps = camps.filter(cluster=my_cluster)
    my_requests = CampRequest.objects.filter(patient=user).select_related("cluster", "specialization")
    return render(request, "community/camps.html", {
        "clusters": Cluster.objects.filter(is_active=True), "specializations": Specialization.objects.all(),
        "demand": community.demand_table(), "threshold": community.threshold(), "camps": camps,
        "my_requests": my_requests, "my_cluster": my_cluster})


# ------------------------------------------------------------------ CSC operator portal
class RegisterVillagerForm(forms.Form):
    name = forms.CharField(max_length=120)
    phone = forms.CharField(max_length=15, help_text="Used for booking confirmation only")
    age = forms.IntegerField(min_value=0, max_value=120)
    gender = forms.ChoiceField(choices=[("", "---------")] + User.GENDER_CHOICES, required=False)
    cluster = forms.ModelChoiceField(queryset=Cluster.objects.filter(is_active=True))


class OperatorBookForm(forms.Form):
    slot = forms.ModelChoiceField(queryset=TimeSlot.objects.none(), label="Doctor, date and time")
    reason = forms.CharField(max_length=200, required=False)
    consent = forms.BooleanField(required=True, label="The person has given verbal consent to this booking, "
                                                      "and understands only the booking details are shared with the doctor.")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        today = timezone.localdate()
        slots = TimeSlot.objects.filter(is_booked=False, is_blocked=False, date__gte=today,
                                        date__lte=today + timedelta(days=14), doctor__status=DoctorProfile.APPROVED)
        self.fields["slot"].queryset = slots.select_related("doctor__user", "doctor__specialization").order_by("date", "start_time")
        self.fields["slot"].label_from_instance = lambda s: (
            f"{s.date:%a %d %b} {s.start_time:%I:%M %p} - {s.doctor.name}"
            + (f" (camp at {s.camp.venue})" if s.camp_id else ""))


@operator_required
def operator_dashboard(request):
    reg_form = RegisterVillagerForm()
    q = request.GET.get("q", "").strip()
    villagers = User.objects.filter(created_by_operator=request.user)
    if q:
        villagers = villagers.filter(Q(first_name__icontains=q) | Q(last_name__icontains=q) | Q(phone__icontains=q))
    if request.method == "POST" and request.POST.get("action") == "register":
        reg_form = RegisterVillagerForm(request.POST)
        if reg_form.is_valid():
            d = reg_form.cleaned_data
            person = community.register_villager(request.user, d["name"], d["phone"], d["age"], d["gender"], d["cluster"])
            log_action(request.user, "create", person, details="registered by CSC operator")
            messages.success(request, f"{person.display_name} registered. Now choose a slot to book.")
            return redirect("appointments:operator_book", pk=person.pk)
    return render(request, "community/operator_dashboard.html", {
        "reg_form": reg_form, "villagers": villagers.order_by("-date_joined")[:100], "q": q,
        "bookings": community.operator_bookings(request.user)[:50]})


@operator_required
def operator_book(request, pk):
    person = get_object_or_404(User, pk=pk, created_by_operator=request.user)
    if request.method == "POST":
        form = OperatorBookForm(request.POST)
        if form.is_valid():
            try:
                appt = community.operator_book(request.user, person, form.cleaned_data["slot"].pk,
                                               form.cleaned_data["reason"], f"Verbal consent recorded by operator {request.user.username}")
            except BookingError as exc:
                messages.error(request, str(exc))
            else:
                log_action(request.user, "create", appt, details=f"operator booking for {person.display_name}")
                messages.success(request, "Booked. Print the receipt below.")
                return redirect("appointments:receipt", pk=appt.pk)
    else:
        form = OperatorBookForm()
    return render(request, "community/operator_book.html", {"person": person, "form": form})


@operator_required
def operator_booking_history(request):
    return render(request, "community/operator_bookings.html", {"bookings": community.operator_bookings(request.user)})


# ------------------------------------------------------------------ admin: community management
class CampForm(forms.Form):
    doctor = forms.ModelChoiceField(queryset=DoctorProfile.objects.filter(status=DoctorProfile.APPROVED))
    cluster = forms.ModelChoiceField(queryset=Cluster.objects.filter(is_active=True))
    venue = forms.CharField(max_length=200)
    date = forms.DateField(widget=forms.DateInput(attrs={"type": "date"}))
    start_time = forms.TimeField(widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"), initial="10:00")
    end_time = forms.TimeField(widget=forms.TimeInput(attrs={"type": "time"}, format="%H:%M"), initial="14:00")
    slot_minutes = forms.IntegerField(min_value=5, max_value=60, initial=10)
    fee = forms.DecimalField(min_value=0, max_digits=8, decimal_places=2, initial=0)

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        if data["date"] < timezone.localdate():
            raise forms.ValidationError("The camp date cannot be in the past.")
        if data["end_time"] <= data["start_time"]:
            raise forms.ValidationError("End time must be after start time.")
        return data


@admin_required
def community_admin(request):
    if request.method == "POST":
        form = CampForm(request.POST)
        if form.is_valid():
            d = form.cleaned_data
            camp, created = community.schedule_camp(
                request.user, d["doctor"], d["cluster"], d["venue"], d["date"], d["start_time"], d["end_time"],
                d["slot_minutes"], d["fee"])
            messages.success(request, f"Camp scheduled with {created} bookable slots. Requesters have been notified.")
            return redirect("appointments:community_admin")
    else:
        form = CampForm()
    return render(request, "community/admin_community.html", {
        "form": form, "demand": community.demand_table(), "threshold": community.threshold(),
        "camps": SpecialistCamp.objects.select_related("doctor__user", "doctor__specialization", "cluster")[:30],
        "operators": User.objects.filter(role=User.OPERATOR), "bookings": Appointment.objects.filter(
            booked_by_operator__isnull=False).select_related("patient", "booked_by_operator", "slot")[:50]})
