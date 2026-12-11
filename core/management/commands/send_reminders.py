"""Send appointment and medicine/water reminders.

Run every minute or so (Windows Task Scheduler / cron), or keep it running:
    python manage.py send_reminders --loop
"""
import time
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

from appointments.models import Appointment
from appointments.services import release_expired_holds
from awareness.models import MedicineReminder
from core.utils import notify


def run_once(stdout=None):
    now = timezone.now()
    local = timezone.localtime(now)
    sent = 0

    # 1) appointment reminders: 24h before; frequent no-show patients also get a 2h reminder
    upcoming = Appointment.objects.filter(
        status=Appointment.BOOKED, slot__date__gte=local.date(), slot__date__lte=local.date() + timedelta(days=2),
    ).select_related("patient", "slot", "doctor__user", "dependent")
    for appt in upcoming:
        until = appt.slot.start_datetime - now
        link = reverse("appointments:detail", args=[appt.pk])
        when = f"{appt.slot.date:%d %b} at {appt.slot.start_time:%I:%M %p}"
        if timedelta(0) < until <= timedelta(hours=24) and not appt.reminder_24h_sent:
            notify(appt.patient, f"Reminder: appointment for {appt.booked_for} with {appt.doctor.name} on {when}.",
                   link=link, subject="Appointment reminder")
            appt.reminder_24h_sent = True
            appt.save(update_fields=["reminder_24h_sent"])
            sent += 1
        extra = appt.patient.is_frequent_no_show
        if extra and timedelta(0) < until <= timedelta(hours=2) and not appt.reminder_2h_sent:
            notify(appt.patient, f"Your appointment is in less than 2 hours ({when}). Please arrive on time or cancel in advance "
                                 "so others can use the slot.", link=link, subject="Appointment starts soon")
            appt.reminder_2h_sent = True
            appt.save(update_fields=["reminder_2h_sent"])
            sent += 1

    # 2) medicine and water reminders (daily, at the set time)
    due = MedicineReminder.objects.filter(active=True, time__lte=local.time()).filter(
        Q(last_sent_date__isnull=True) | Q(last_sent_date__lt=local.date())).select_related("user")
    for rem in due:
        label = "Time to drink water" if rem.kind == MedicineReminder.WATER else "Medicine reminder"
        text = f"{label}: {rem.name}" + (f" ({rem.dosage})" if rem.dosage else "")
        notify(rem.user, text, link=reverse("awareness:reminders"), subject=label)
        rem.last_sent_date = local.date()
        rem.save(update_fields=["last_sent_date"])
        sent += 1

    # 3) waitlist: pass expired holds to the next patient in line
    released = release_expired_holds()
    if stdout:
        stdout.write(f"{local:%H:%M:%S} sent={sent} waitlist_released={released}")
    return sent


class Command(BaseCommand):
    help = "Send appointment reminders, medicine/water reminders and release expired waitlist holds."

    def add_arguments(self, parser):
        parser.add_argument("--loop", action="store_true", help="Keep running, checking every 60 seconds")

    def handle(self, *args, **options):
        if options["loop"]:
            self.stdout.write("Reminder loop started. Press Ctrl+C to stop.")
            try:
                while True:
                    run_once(self.stdout)
                    time.sleep(60)
            except KeyboardInterrupt:
                self.stdout.write("Stopped.")
        else:
            run_once(self.stdout)
