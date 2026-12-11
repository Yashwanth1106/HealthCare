"""Run with:  python manage.py test"""
from datetime import time, timedelta

from django.test import TestCase
from django.utils import timezone

from accounts.models import User

from . import services
from .models import Appointment, DoctorProfile, Specialization, TimeSlot, Waitlist
from .services import BookingError


class BookingFlowTests(TestCase):
    def setUp(self):
        self.spec = Specialization.objects.create(name="General", keywords="fever, cough, body pain")
        doc_user = User.objects.create_user("doc", password="x", role="doctor", first_name="Dee", last_name="One", email="d@example.com")
        self.doctor = DoctorProfile.objects.create(
            user=doc_user, specialization=self.spec, qualification="MBBS", license_no="L1",
            status=DoctorProfile.APPROVED, consult_minutes=10)
        self.p1 = User.objects.create_user("p1", password="x", email="p1@example.com")
        self.p2 = User.objects.create_user("p2", password="x", email="p2@example.com")
        tomorrow = timezone.localdate() + timedelta(days=1)
        services.generate_slots(self.doctor, tomorrow, tomorrow, time(9, 0), time(10, 0), 15)
        self.slots = list(TimeSlot.objects.filter(doctor=self.doctor).order_by("start_time"))

    def test_booking_marks_slot_booked(self):
        appt = services.book_slot(self.p1, self.slots[0].pk, reason="Fever")
        self.slots[0].refresh_from_db()
        self.assertTrue(self.slots[0].is_booked)
        self.assertEqual(appt.status, Appointment.BOOKED)

    def test_double_booking_is_blocked(self):
        services.book_slot(self.p1, self.slots[0].pk)
        with self.assertRaises(BookingError):
            services.book_slot(self.p2, self.slots[0].pk)

    def test_waitlist_hold_after_cancel(self):
        appt = services.book_slot(self.p1, self.slots[0].pk)
        Waitlist.objects.create(patient=self.p2, slot=self.slots[0])
        services.cancel_appointment(appt, actor=self.p1)
        self.slots[0].refresh_from_db()
        self.assertEqual(self.slots[0].held_for_id, self.p2.id)
        with self.assertRaises(BookingError):  # p1 cannot grab the held slot
            services.book_slot(self.p1, self.slots[0].pk)
        services.book_slot(self.p2, self.slots[0].pk)  # p2 can

    def test_priority_patient_is_seen_first(self):
        normal = services.book_slot(self.p1, self.slots[0].pk)
        urgent = services.book_slot(self.p2, self.slots[1].pk, priority=True)
        self.assertEqual(services.queue_ahead(urgent), 0)
        self.assertEqual(services.queue_ahead(normal), 1)  # the priority patient goes first
        self.assertEqual(services.estimated_wait_minutes(normal), 10)

    def test_leave_flags_appointments(self):
        appt = services.book_slot(self.p1, self.slots[0].pk)
        day = self.slots[0].date
        _, affected = services.apply_leave(self.doctor, day, day, "Conference")
        appt.refresh_from_db()
        self.assertEqual(affected, 1)
        self.assertEqual(appt.status, Appointment.NEEDS_RESCHEDULE)
        self.assertTrue(TimeSlot.objects.filter(doctor=self.doctor, date=day, is_blocked=True).exists())

    def test_urgent_slot_is_earliest(self):
        slot = services.find_urgent_slot(doctor=self.doctor)
        self.assertEqual(slot.pk, self.slots[0].pk)

    def test_symptom_recommender(self):
        results, emergency = services.recommend_specializations("I have fever and a bad cough")
        self.assertEqual(results[0]["spec"], self.spec)
        self.assertFalse(emergency)
        _, emergency = services.recommend_specializations("sudden chest pain")
        self.assertTrue(emergency)


class CommunityAndInsightTests(TestCase):
    """Camp trigger, operator consent, longitudinal insight maths and doctor privacy."""

    def setUp(self):
        from appointments.models import Cluster, Specialization as Spec
        from . import community
        self.spec = Spec.objects.create(name="Cardiology", keywords="chest pain")
        self.cluster = Cluster.objects.create(name="Test Cluster")
        self.admin = User.objects.create_user("adm", password="x", role="admin", email="a@example.com")
        self.operator = User.objects.create_user("op", password="x", role="operator")
        doc_user = User.objects.create_user("doc2", password="x", role="doctor", email="d2@example.com")
        self.doctor = DoctorProfile.objects.create(
            user=doc_user, specialization=self.spec, qualification="MD", license_no="L9",
            status=DoctorProfile.APPROVED, fees=500)
        self.community = community

    def test_demand_threshold_flags_ready(self):
        from django.test import override_settings
        with override_settings(COMMUNITY_CAMP_THRESHOLD=2):
            for i in range(2):
                p = User.objects.create_user(f"v{i}", password="x")
                self.community.add_request(p, self.cluster, self.spec)
            rows = self.community.demand_table()
            self.assertEqual(rows[0]["count"], 2)
            self.assertTrue(rows[0]["ready"])

    def test_operator_booking_requires_consent(self):
        from datetime import time as t
        tomorrow = timezone.localdate() + timedelta(days=1)
        services.generate_slots(self.doctor, tomorrow, tomorrow, t(9, 0), t(9, 30), 15)
        slot = TimeSlot.objects.filter(doctor=self.doctor).first()
        person = self.community.register_villager(self.operator, "Ravi Test", "9000000000", 45, "M", self.cluster)
        with self.assertRaises(BookingError):
            self.community.operator_book(self.operator, person, slot.pk, "Fever", "")
        appt = self.community.operator_book(self.operator, person, slot.pk, "Fever", "Verbal consent recorded")
        self.assertTrue(appt.consent_given)
        self.assertEqual(appt.booked_by_operator, self.operator)

    def test_insight_percent_and_trend(self):
        from .insights import metric_insight
        from datetime import date
        pts = [(date(2026, 3, 1), 120.0), (date(2026, 3, 20), 134.4)]
        ins = metric_insight(pts, "sys")
        self.assertEqual(ins["pct_since_first"], 12.0)
        self.assertIn("up 12%", ins["message"])

    def test_doctor_without_booking_cannot_open_profile(self):
        from django.test import Client
        other = User.objects.create_user("stranger", password="x", role="doctor")
        DoctorProfile.objects.create(user=other, specialization=self.spec, qualification="MD", license_no="L10",
                                     status=DoctorProfile.APPROVED)
        patient = User.objects.create_user("pat", password="x", role="patient")
        client = Client()
        client.login(username="doc2", password="x")
        response = client.get(f"/appointments/doctor/patients/{patient.pk}/")  # no booking with this patient
        self.assertEqual(response.status_code, 403)
