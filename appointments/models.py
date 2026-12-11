import uuid
from datetime import date, datetime
from decimal import Decimal

from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Q
from django.utils import timezone


class Specialization(models.Model):
    name = models.CharField(max_length=80, unique=True)
    description = models.CharField(max_length=255, blank=True)
    keywords = models.TextField(blank=True, help_text="Comma-separated symptoms/terms used by the symptom recommender")

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class DoctorProfile(models.Model):
    PENDING, APPROVED, REJECTED = "pending", "approved", "rejected"
    STATUS_CHOICES = [(PENDING, "Pending verification"), (APPROVED, "Approved"), (REJECTED, "Rejected")]

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="doctor_profile")
    specialization = models.ForeignKey(Specialization, on_delete=models.PROTECT, related_name="doctors")
    experience_years = models.PositiveSmallIntegerField(default=0)
    qualification = models.CharField(max_length=120)
    license_no = models.CharField(max_length=60)
    fees = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    consult_minutes = models.PositiveSmallIntegerField(default=15)
    bio = models.TextField(blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default=PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"DoctorProfile #{self.pk}"

    @property
    def name(self):
        return f"Dr. {self.user.get_full_name() or self.user.username}"

    @property
    def avg_rating(self):
        return self.reviews.aggregate(a=Avg("rating"))["a"]


class DoctorLeave(models.Model):
    """Doctor leave: affected patients are notified and asked to reschedule."""

    doctor = models.ForeignKey(DoctorProfile, on_delete=models.CASCADE, related_name="leaves")
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-start_date"]

    def __str__(self):
        return f"Leave #{self.pk}"


class Cluster(models.Model):
    """A group of nearby villages served together (used for community demand and camps)."""

    name = models.CharField(max_length=100, unique=True)
    district = models.CharField(max_length=100, blank=True)
    villages = models.CharField(max_length=300, blank=True, help_text="Comma-separated village names (shown as hints)")
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    @property
    def village_list(self):
        return [v.strip() for v in self.villages.split(",") if v.strip()]


class SpecialistCamp(models.Model):
    """A specialist camp scheduled by the admin once community demand reaches the threshold.
    Its time slots are ordinary TimeSlot rows linked to this camp, so booking, queue,
    records and billing all reuse the normal appointment flow."""

    SCHEDULED, COMPLETED = "scheduled", "completed"
    STATUS_CHOICES = [(SCHEDULED, "Scheduled"), (COMPLETED, "Completed")]

    doctor = models.ForeignKey(DoctorProfile, on_delete=models.PROTECT, related_name="camps")
    cluster = models.ForeignKey("Cluster", on_delete=models.PROTECT, related_name="camps")
    venue = models.CharField(max_length=200)
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    slot_minutes = models.PositiveSmallIntegerField(default=10)
    fee = models.DecimalField(max_digits=8, decimal_places=2, default=0, help_text="Consultation fee at the camp (0 = free)")
    notes = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=12, choices=STATUS_CHOICES, default=SCHEDULED)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date", "start_time"]

    def __str__(self):
        return f"Camp #{self.pk}"

    @property
    def title(self):
        return f"{self.doctor.specialization.name} camp - {self.cluster.name}"

    @property
    def free_slots_count(self):
        return self.slots.filter(is_booked=False, is_blocked=False).count()


class TimeSlot(models.Model):
    doctor = models.ForeignKey(DoctorProfile, on_delete=models.CASCADE, related_name="slots")
    date = models.DateField()
    start_time = models.TimeField()
    end_time = models.TimeField()
    is_booked = models.BooleanField(default=False)
    is_blocked = models.BooleanField(default=False)  # doctor on leave
    # smart waitlist: slot is held for the first waitlisted patient for a short time
    held_for = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    held_until = models.DateTimeField(null=True, blank=True)
    # slots created for a community specialist camp are not shown in the doctor's normal calendar
    camp = models.ForeignKey("SpecialistCamp", null=True, blank=True, on_delete=models.CASCADE, related_name="slots")

    class Meta:
        ordering = ["date", "start_time"]
        unique_together = ("doctor", "date", "start_time")

    def __str__(self):
        return f"{self.date} {self.start_time:%H:%M}"

    @property
    def start_datetime(self):
        return timezone.make_aware(datetime.combine(self.date, self.start_time))

    @property
    def is_held(self):
        return bool(self.held_until and self.held_until > timezone.now())


class Appointment(models.Model):
    BOOKED, COMPLETED, CANCELLED, NO_SHOW, NEEDS_RESCHEDULE = (
        "booked", "completed", "cancelled", "no_show", "needs_reschedule")
    STATUS_CHOICES = [
        (BOOKED, "Booked"), (COMPLETED, "Completed"), (CANCELLED, "Cancelled"),
        (NO_SHOW, "No-show"), (NEEDS_RESCHEDULE, "Needs rescheduling"),
    ]

    patient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="appointments")
    dependent = models.ForeignKey("accounts.Dependent", null=True, blank=True, on_delete=models.SET_NULL, related_name="appointments")
    doctor = models.ForeignKey(DoctorProfile, on_delete=models.CASCADE, related_name="appointments")
    slot = models.ForeignKey(TimeSlot, on_delete=models.PROTECT, related_name="appointments")
    reason = models.CharField(max_length=200, blank=True)
    symptoms = models.TextField(blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=BOOKED)
    priority = models.BooleanField(default=False)      # emergency priority booking
    is_followup = models.BooleanField(default=False)   # follow-up booking
    checked_in = models.BooleanField(default=False)    # QR check-in
    token = models.UUIDField(default=uuid.uuid4, editable=False, unique=True)
    reminder_24h_sent = models.BooleanField(default=False)
    reminder_2h_sent = models.BooleanField(default=False)
    # CSC operator booking on behalf of a villager (privacy: consent is recorded)
    booked_by_operator = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="operator_bookings")
    consent_given = models.BooleanField(default=False)
    consent_note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["slot__date", "slot__start_time"]
        constraints = [
            # double-booking prevention at database level (not enforced on MySQL; the
            # booking service also locks the slot row inside a transaction)
            models.UniqueConstraint(fields=["slot"], condition=Q(status="booked"), name="uniq_active_booking_per_slot"),
        ]

    def __str__(self):
        return f"Appointment #{self.pk}"

    @property
    def booked_for(self):
        if self.dependent_id:
            return self.dependent.name
        return self.patient.display_name

    @property
    def is_open(self):
        return self.status in (self.BOOKED, self.NEEDS_RESCHEDULE)


class Waitlist(models.Model):
    patient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="waitlist_entries")
    slot = models.ForeignKey(TimeSlot, on_delete=models.CASCADE, related_name="waitlist")
    notified = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("patient", "slot")
        ordering = ["created_at"]

    def __str__(self):
        return f"Waitlist #{self.pk}"


class Review(models.Model):
    appointment = models.OneToOneField(Appointment, on_delete=models.CASCADE, related_name="review")
    patient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews")
    doctor = models.ForeignKey(DoctorProfile, on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Review #{self.pk}"


class MedicalRecord(models.Model):
    appointment = models.OneToOneField(Appointment, on_delete=models.CASCADE, related_name="record")
    diagnosis = models.CharField(max_length=200, blank=True)
    notes = models.TextField(blank=True)
    prescription = models.TextField(blank=True)
    file = models.FileField(upload_to="records/", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Record #{self.pk}"


class Bill(models.Model):
    """Bill for one completed appointment: consultation fee plus optional extra charges."""

    CASH, ONLINE, FREE = "cash", "online", "free"
    MODE_CHOICES = [(CASH, "Cash at clinic"), (ONLINE, "Online / UPI"), (FREE, "Free (camp / waived)")]

    appointment = models.OneToOneField(Appointment, on_delete=models.CASCADE, related_name="bill")
    consultation_fee = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    extra_description = models.CharField(max_length=200, blank=True)
    extra_amount = models.DecimalField(max_digits=8, decimal_places=2, default=0)
    is_paid = models.BooleanField(default=False)
    payment_mode = models.CharField(max_length=10, choices=MODE_CHOICES, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Bill #{self.pk}"

    @property
    def number(self):
        return f"HC-{self.pk:06d}"

    @property
    def total(self):
        return (self.consultation_fee or Decimal("0")) + (self.extra_amount or Decimal("0"))


class HistoryEntry(models.Model):
    """Patient-maintained medical history (conditions, surgeries, allergies, medicines).
    The patient decides per entry whether doctors may see it."""

    CONDITION, SURGERY, ALLERGY, MEDICINE = "condition", "surgery", "allergy", "medicine"
    KIND_CHOICES = [(CONDITION, "Past / chronic condition"), (SURGERY, "Surgery or procedure"),
                    (ALLERGY, "Allergy"), (MEDICINE, "Medicine")]

    patient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="history_entries")
    dependent = models.ForeignKey("accounts.Dependent", null=True, blank=True, on_delete=models.CASCADE, related_name="history_entries")
    kind = models.CharField(max_length=10, choices=KIND_CHOICES)
    title = models.CharField(max_length=120)
    detail = models.CharField(max_length=255, blank=True, help_text="Dose, reaction, hospital, notes")
    year = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Year it started / happened")
    is_current = models.BooleanField(default=True, help_text="Still ongoing / still taking (conditions and medicines)")
    shared_with_doctors = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["kind", "-is_current", "title"]

    def __str__(self):
        return f"History #{self.pk}"


class Vitals(models.Model):
    """One set of readings (blood pressure, sugar, weight) used for the health insights charts."""

    FASTING, POST_MEAL, RANDOM = "fasting", "post_meal", "random"
    SUGAR_CHOICES = [(FASTING, "Fasting"), (POST_MEAL, "After meal"), (RANDOM, "Random")]

    patient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="vitals")
    dependent = models.ForeignKey("accounts.Dependent", null=True, blank=True, on_delete=models.CASCADE, related_name="vitals")
    appointment = models.OneToOneField(Appointment, null=True, blank=True, on_delete=models.SET_NULL, related_name="vitals")
    recorded_on = models.DateField(default=date.today)
    systolic = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(60), MaxValueValidator(260)])
    diastolic = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(30), MaxValueValidator(160)])
    sugar = models.PositiveSmallIntegerField(null=True, blank=True, validators=[MinValueValidator(30), MaxValueValidator(600)],
                                             help_text="Blood sugar in mg/dL")
    sugar_context = models.CharField(max_length=10, choices=SUGAR_CHOICES, default=FASTING)
    weight = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True,
                                 validators=[MinValueValidator(2), MaxValueValidator(300)], help_text="Weight in kg")
    recorded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    by_doctor = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["recorded_on", "created_at"]
        verbose_name_plural = "vitals"

    def __str__(self):
        return f"Vitals #{self.pk}"


class PrescriptionItem(models.Model):
    """One medicine line on a prescription: name, dosage, frequency and duration."""

    record = models.ForeignKey(MedicalRecord, on_delete=models.CASCADE, related_name="items")
    medicine = models.CharField(max_length=120)
    dosage = models.CharField(max_length=60, blank=True, help_text="e.g. 500 mg")
    frequency = models.CharField(max_length=60, blank=True, help_text="e.g. 1-0-1 after food")
    duration = models.CharField(max_length=60, blank=True, help_text="e.g. 5 days")

    class Meta:
        ordering = ["pk"]

    def __str__(self):
        return self.medicine


class CampRequest(models.Model):
    """Community demand: a patient asks for a specialist for their cluster."""

    patient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="camp_requests")
    cluster = models.ForeignKey(Cluster, on_delete=models.CASCADE, related_name="requests")
    specialization = models.ForeignKey(Specialization, on_delete=models.CASCADE, related_name="camp_requests")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("patient", "cluster", "specialization")

    def __str__(self):
        return f"CampRequest #{self.pk}"
