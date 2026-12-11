"""Community demand-based booking: demand counting, the admin camp trigger and CSC operator bookings."""
import secrets
from datetime import datetime, timedelta

from django.conf import settings
from django.db import transaction
from django.db.models import Count
from django.urls import reverse

from accounts.models import User
from core.utils import notify

from .models import (Appointment, CampRequest, Cluster, DoctorProfile, SpecialistCamp,
                     Specialization, TimeSlot)
from .services import BookingError, book_slot


def threshold():
    return getattr(settings, "COMMUNITY_CAMP_THRESHOLD", 25)


def demand_table():
    """Rows for the admin and patient pages: cluster x specialization request counts."""
    rows = []
    counts = {(r["cluster_id"], r["specialization_id"]): r["n"] for r in
              CampRequest.objects.values("cluster_id", "specialization_id").annotate(n=Count("id"))}
    for cluster in Cluster.objects.filter(is_active=True):
        for spec in Specialization.objects.all():
            n = counts.get((cluster.pk, spec.pk), 0)
            if n:
                rows.append({"cluster": cluster, "spec": spec, "count": n,
                             "ready": n >= threshold(),
                             "percent": min(100, round(n * 100 / max(threshold(), 1)))})
    rows.sort(key=lambda r: -r["count"])
    return rows


def add_request(patient, cluster, spec):
    """Record a patient's request. Alerts all admins the first time the threshold is reached."""
    req, created = CampRequest.objects.get_or_create(patient=patient, cluster=cluster, specialization=spec)
    if created:
        total = CampRequest.objects.filter(cluster=cluster, specialization=spec).count()
        if total == threshold():
            for admin in User.objects.filter(role=User.ADMIN, is_active=True):
                notify(admin, f"Demand reached {total} for {spec.name} in {cluster.name}. Schedule a camp.",
                       link=reverse("appointments:community_admin"), send_email=False)
    return req, created


@transaction.atomic
def schedule_camp(admin, doctor, cluster, venue, day, start_time, end_time, slot_minutes, fee, notes=""):
    """Admin schedules a specialist camp. Creates the camp and its own bookable slots, then notifies requesters."""
    camp = SpecialistCamp.objects.create(
        doctor=doctor, cluster=cluster, venue=venue, date=day, start_time=start_time, end_time=end_time,
        slot_minutes=slot_minutes, fee=fee, notes=notes, created_by=admin)
    cur = datetime.combine(day, start_time)
    end = datetime.combine(day, end_time)
    created = 0
    while cur + timedelta(minutes=slot_minutes) <= end:
        TimeSlot.objects.create(doctor=doctor, date=day, start_time=cur.time(),
                                end_time=(cur + timedelta(minutes=slot_minutes)).time(), camp=camp)
        created += 1
        cur += timedelta(minutes=slot_minutes)
    requesters = CampRequest.objects.filter(cluster=cluster, specialization=doctor.specialization).select_related("patient")
    for req in requesters:
        notify(req.patient, f"A {doctor.specialization.name} camp is scheduled in {cluster.name} on {day:%d %b} at {venue}. "
               f"Book your slot now.", link=reverse("appointments:camps"), subject="Specialist camp scheduled")
    return camp, created


def register_villager(operator, name, phone, age, gender, cluster):
    """A CSC operator registers a person who has no login. The account has no usable password."""
    first, _, last = name.strip().partition(" ")
    username = f"csc{secrets.token_hex(4)}"
    user = User(username=username, first_name=first, last_name=last, phone=phone, age=age, gender=gender,
                role=User.PATIENT, cluster=cluster, created_by_operator=operator)
    user.set_unusable_password()
    user.save()
    return user


def operator_book(operator, patient, slot_id, reason, consent_note):
    """Book a slot for a villager on behalf of them. Consent is mandatory and audited."""
    if not consent_note:
        raise BookingError("Consent from the person is required before booking.")
    appt = book_slot(patient, slot_id, reason=reason or "Booked by CSC operator")
    appt.booked_by_operator = operator
    appt.consent_given = True
    appt.consent_note = consent_note[:200]
    appt.save(update_fields=["booked_by_operator", "consent_given", "consent_note"])
    return appt


def operator_bookings(operator):
    return (Appointment.objects.filter(booked_by_operator=operator)
            .select_related("patient", "doctor__user", "doctor__specialization", "slot")
            .order_by("-slot__date", "-slot__start_time"))
