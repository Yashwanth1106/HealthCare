"""Business logic for booking: slots, waitlist, priority, queue, leave."""
import re
from datetime import datetime, timedelta

from django.db import transaction
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from core.utils import notify

from .models import (Appointment, DoctorLeave, DoctorProfile, Specialization,
                     TimeSlot, Waitlist)

HOLD_MINUTES = 30


class BookingError(Exception):
    """Raised with a user-friendly message when a booking rule is violated."""


# ---------------------------------------------------------------- booking
@transaction.atomic
def book_slot(patient, slot_id, dependent=None, reason="", symptoms="", priority=False, is_followup=False):
    """Book a slot safely. The slot row is locked (select_for_update) so two patients
    cannot book the same slot at the same time (double-booking prevention)."""
    try:
        slot = TimeSlot.objects.select_for_update().get(pk=slot_id)
    except TimeSlot.DoesNotExist:
        raise BookingError("That slot does not exist.")
    doctor = DoctorProfile.objects.select_related("user").get(pk=slot.doctor_id)
    now = timezone.now()

    if doctor.status != DoctorProfile.APPROVED:
        raise BookingError("This doctor is not available for booking.")
    if slot.is_blocked:
        raise BookingError("The doctor is on leave for this slot.")
    if slot.is_booked:
        raise BookingError("This slot was just booked by someone else. You can join the waitlist.")
    if slot.start_datetime < now:
        raise BookingError("This slot is in the past.")
    if slot.held_for_id and slot.held_until and slot.held_until > now and slot.held_for_id != patient.id:
        raise BookingError("This slot is temporarily held for a waitlisted patient. Please try again later.")
    clash = Appointment.objects.filter(
        patient=patient, dependent=dependent, status=Appointment.BOOKED,
        slot__date=slot.date, slot__start_time=slot.start_time,
    ).exists()
    if clash:
        raise BookingError("You already have an appointment at this time.")

    appt = Appointment.objects.create(
        patient=patient, dependent=dependent, doctor=doctor, slot=slot,
        reason=reason[:200], symptoms=symptoms, priority=priority, is_followup=is_followup,
    )
    slot.is_booked = True
    slot.held_for = None
    slot.held_until = None
    slot.save(update_fields=["is_booked", "held_for", "held_until"])
    Waitlist.objects.filter(patient=patient, slot=slot).delete()

    when = f"{slot.date:%d %b %Y} at {slot.start_time:%I:%M %p}"
    notify(patient, f"Appointment confirmed with {doctor.name} for {appt.booked_for} on {when}.",
           link=reverse("appointments:detail", args=[appt.pk]), subject="Appointment confirmed")
    notify(doctor.user, f"New {'PRIORITY ' if priority else ''}appointment: {appt.booked_for} on {when}.",
           link=reverse("appointments:doctor_dashboard"), send_email=False)
    return appt


@transaction.atomic
def cancel_appointment(appt, actor=None, silent=False):
    if appt.status not in (Appointment.BOOKED, Appointment.NEEDS_RESCHEDULE):
        raise BookingError("Only upcoming appointments can be cancelled.")
    appt.status = Appointment.CANCELLED
    appt.save(update_fields=["status"])
    slot = TimeSlot.objects.select_for_update().get(pk=appt.slot_id)
    slot.is_booked = False
    slot.save(update_fields=["is_booked"])
    if not slot.is_blocked:
        offer_to_waitlist(slot)
    if not silent and actor is not None:
        when = f"{slot.date:%d %b} {slot.start_time:%I:%M %p}"
        if actor.id == appt.patient_id:
            notify(appt.doctor.user, f"{appt.booked_for} cancelled the appointment on {when}.", send_email=False)
        else:
            notify(appt.patient, f"{appt.doctor.name} cancelled your appointment on {when}. Please book another slot.",
                   link=reverse("appointments:doctor_detail", args=[appt.doctor_id]), subject="Appointment cancelled")


def offer_to_waitlist(slot):
    """Smart waitlist: hold the freed slot for the first patient in line and notify them."""
    entry = slot.waitlist.filter(notified=False).select_related("patient").order_by("created_at").first()
    if not entry:
        return None
    slot.held_for = entry.patient
    slot.held_until = timezone.now() + timedelta(minutes=HOLD_MINUTES)
    slot.save(update_fields=["held_for", "held_until"])
    entry.notified = True
    entry.save(update_fields=["notified"])
    notify(entry.patient,
           f"A slot you were waiting for just opened ({slot.date:%d %b} {slot.start_time:%I:%M %p}). "
           f"It is held for you for {HOLD_MINUTES} minutes.",
           link=reverse("appointments:book", args=[slot.pk]), subject="Your waitlisted slot is available")
    return entry


def release_expired_holds():
    """Called by the reminder command: if the held patient did not book in time, offer to the next one."""
    now = timezone.now()
    count = 0
    for slot in TimeSlot.objects.filter(is_booked=False, is_blocked=False, held_until__isnull=False, held_until__lte=now):
        slot.held_for = None
        slot.held_until = None
        slot.save(update_fields=["held_for", "held_until"])
        if offer_to_waitlist(slot):
            count += 1
    return count


@transaction.atomic
def reschedule_appointment(appt, new_slot_id):
    if appt.status not in (Appointment.BOOKED, Appointment.NEEDS_RESCHEDULE):
        raise BookingError("Only upcoming appointments can be rescheduled.")
    new_slot = TimeSlot.objects.get(pk=new_slot_id)
    if new_slot.doctor_id != appt.doctor_id:
        raise BookingError("Please choose a slot with the same doctor.")
    new_appt = book_slot(appt.patient, new_slot_id, dependent=appt.dependent, reason=appt.reason,
                         symptoms=appt.symptoms, priority=appt.priority, is_followup=appt.is_followup)
    cancel_appointment(appt, silent=True)
    return new_appt


# ---------------------------------------------------------------- priority
def find_urgent_slot(doctor=None, specialization=None):
    """Earliest free future slot (emergency priority booking)."""
    now = timezone.now()
    local = timezone.localtime(now)
    qs = TimeSlot.objects.filter(is_booked=False, is_blocked=False, doctor__status=DoctorProfile.APPROVED)
    qs = qs.filter(Q(date__gt=local.date()) | Q(date=local.date(), start_time__gt=local.time()))
    qs = qs.filter(Q(held_until__isnull=True) | Q(held_until__lte=now))
    if doctor:
        qs = qs.filter(doctor=doctor)
    if specialization:
        qs = qs.filter(doctor__specialization=specialization)
    return qs.order_by("date", "start_time").first()


# ---------------------------------------------------------------- queue
def queue_ahead(appt):
    """Patients ahead on the same day. Priority patients are seen first."""
    same_day = Appointment.objects.filter(
        doctor=appt.doctor, slot__date=appt.slot.date, status=Appointment.BOOKED).exclude(pk=appt.pk)
    earlier = Q(slot__start_time__lt=appt.slot.start_time)
    if appt.priority:
        return same_day.filter(priority=True).filter(earlier).count()
    return same_day.filter(Q(priority=True) | earlier).count()


def estimated_wait_minutes(appt):
    return queue_ahead(appt) * appt.doctor.consult_minutes


# ---------------------------------------------------------------- leave
@transaction.atomic
def apply_leave(doctor, start_date, end_date, reason=""):
    leave = DoctorLeave.objects.create(doctor=doctor, start_date=start_date, end_date=end_date, reason=reason)
    slots = TimeSlot.objects.filter(doctor=doctor, date__range=(start_date, end_date))
    affected = list(Appointment.objects.filter(slot__in=slots, status=Appointment.BOOKED)
                    .select_related("patient", "slot", "dependent"))
    for appt in affected:
        appt.status = Appointment.NEEDS_RESCHEDULE
        appt.save(update_fields=["status"])
        notify(appt.patient,
               f"{doctor.name} is on leave on {appt.slot.date:%d %b}. Your appointment needs rescheduling - please choose a new slot.",
               link=reverse("appointments:reschedule", args=[appt.pk]), subject="Please reschedule your appointment")
    slots.update(is_blocked=True)
    return leave, len(affected)


# ---------------------------------------------------------------- slots
def generate_slots(doctor, start_date, end_date, start_time, end_time, minutes, skip_weekends=False):
    created = 0
    day = start_date
    while day <= end_date:
        on_leave = DoctorLeave.objects.filter(doctor=doctor, start_date__lte=day, end_date__gte=day).exists()
        if not on_leave and not (skip_weekends and day.weekday() >= 5):
            cur = datetime.combine(day, start_time)
            end = datetime.combine(day, end_time)
            while cur + timedelta(minutes=minutes) <= end:
                _, was_created = TimeSlot.objects.get_or_create(
                    doctor=doctor, date=day, start_time=cur.time(),
                    defaults={"end_time": (cur + timedelta(minutes=minutes)).time()},
                )
                created += int(was_created)
                cur += timedelta(minutes=minutes)
        day += timedelta(days=1)
    return created


# ---------------------------------------------------------------- symptom recommender
EMERGENCY_TERMS = [
    "chest pain", "difficulty breathing", "can't breathe", "cannot breathe", "unconscious", "severe bleeding",
    "stroke", "seizure", "suicidal", "poison", "face drooping", "slurred speech", "heart attack",
]


def recommend_specializations(text):
    """Rule-based keyword scoring. Returns (ranked results, emergency_flag). Not a diagnosis."""
    lowered = (text or "").lower()
    words = set(re.findall(r"[a-z']+", lowered))
    emergency = any(term in lowered for term in EMERGENCY_TERMS)
    results = []
    for spec in Specialization.objects.all():
        matched = []
        for kw in (k.strip().lower() for k in spec.keywords.split(",")):
            if not kw:
                continue
            hit = kw in lowered if " " in kw else kw in words
            if hit:
                matched.append(kw)
        if matched:
            results.append({"spec": spec, "score": len(matched), "matched": matched})
    results.sort(key=lambda r: -r["score"])
    return results, emergency
