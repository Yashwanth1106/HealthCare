from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    """Single user table with a role: patient, doctor or admin."""

    PATIENT, DOCTOR, ADMIN, OPERATOR = "patient", "doctor", "admin", "operator"
    ROLE_CHOICES = [(PATIENT, "Patient"), (DOCTOR, "Doctor"), (ADMIN, "Admin"), (OPERATOR, "CSC Operator")]
    GENDER_CHOICES = [("M", "Male"), ("F", "Female"), ("O", "Other")]

    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default=PATIENT)
    phone = models.CharField(max_length=15, blank=True)
    age = models.PositiveSmallIntegerField(null=True, blank=True)
    gender = models.CharField(max_length=1, choices=GENDER_CHOICES, blank=True)
    blood_group = models.CharField(max_length=5, blank=True)
    address = models.TextField(blank=True)
    # comma-separated awareness categories used by the personalised feed
    interests = models.CharField(max_length=200, blank=True)
    # incremented when a doctor marks an appointment as no-show (feature: no-show flag)
    no_show_count = models.PositiveIntegerField(default=0)
    cluster = models.ForeignKey("appointments.Cluster", null=True, blank=True, on_delete=models.SET_NULL, related_name="residents")
    # patient privacy control: may doctors see visit records from other doctors?
    share_visit_history = models.BooleanField(default=True)
    # set for villagers registered by a CSC operator (they have no login of their own)
    created_by_operator = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="registered_patients")

    def save(self, *args, **kwargs):
        if self.is_superuser:
            self.role = self.ADMIN
        super().save(*args, **kwargs)

    @property
    def is_patient(self):
        return self.role == self.PATIENT and not self.is_superuser

    @property
    def is_doctor(self):
        return self.role == self.DOCTOR

    @property
    def is_operator(self):
        return self.role == self.OPERATOR and not self.is_superuser

    @property
    def is_admin_role(self):
        return self.role == self.ADMIN or self.is_superuser

    @property
    def effective_role(self):
        return self.ADMIN if self.is_admin_role else self.role

    @property
    def is_frequent_no_show(self):
        return self.no_show_count >= 2

    @property
    def age_group(self):
        if self.age is None:
            return "adult"
        if self.age < 13:
            return "child"
        if self.age >= 60:
            return "senior"
        return "adult"

    @property
    def interest_list(self):
        return [i.strip().lower() for i in self.interests.split(",") if i.strip()]

    @property
    def display_name(self):
        return self.get_full_name() or self.username


class Dependent(models.Model):
    """Family member managed by a patient account (feature: family accounts)."""

    owner = models.ForeignKey(User, on_delete=models.CASCADE, related_name="dependents")
    name = models.CharField(max_length=100)
    relation = models.CharField(max_length=40)
    age = models.PositiveSmallIntegerField()
    gender = models.CharField(max_length=1, choices=User.GENDER_CHOICES, blank=True)

    def __str__(self):
        return f"{self.name} ({self.relation})"
