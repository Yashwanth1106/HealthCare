from django.contrib import admin

from .models import (Appointment, Bill, CampRequest, Cluster, DoctorLeave, DoctorProfile,
                     HistoryEntry, MedicalRecord, PrescriptionItem, Review, SpecialistCamp,
                     Specialization, TimeSlot, Vitals, Waitlist)


@admin.register(Specialization)
class SpecializationAdmin(admin.ModelAdmin):
    list_display = ("name", "description")
    search_fields = ("name", "keywords")


@admin.register(DoctorProfile)
class DoctorProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "specialization", "experience_years", "fees", "status")
    list_filter = ("status", "specialization")
    search_fields = ("user__username", "user__first_name", "user__last_name", "license_no")


@admin.register(TimeSlot)
class TimeSlotAdmin(admin.ModelAdmin):
    list_display = ("doctor", "date", "start_time", "is_booked", "is_blocked")
    list_filter = ("is_booked", "is_blocked", "date")


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    list_display = ("id", "patient", "doctor", "slot", "status", "priority", "checked_in")
    list_filter = ("status", "priority")


admin.site.register(DoctorLeave)
admin.site.register(Waitlist)
admin.site.register(Review)
admin.site.register(MedicalRecord)


admin.site.register(Cluster)
admin.site.register(SpecialistCamp)
admin.site.register(CampRequest)
admin.site.register(Bill)
admin.site.register(HistoryEntry)
admin.site.register(Vitals)
admin.site.register(PrescriptionItem)
