from datetime import timedelta

from django import forms
from django.utils import timezone

from .models import Bill, DoctorLeave, HistoryEntry, MedicalRecord, Review, TimeSlot, Vitals

DATE = forms.DateInput(attrs={"type": "date"})
TIME = forms.TimeInput(attrs={"type": "time"}, format="%H:%M")


class SlotGenerationForm(forms.Form):
    start_date = forms.DateField(widget=DATE)
    end_date = forms.DateField(widget=DATE)
    start_time = forms.TimeField(widget=TIME, initial="09:00")
    end_time = forms.TimeField(widget=TIME, initial="13:00")
    minutes = forms.IntegerField(min_value=5, max_value=120, initial=15, label="Minutes per slot")
    skip_weekends = forms.BooleanField(required=False, initial=True)

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        if data["start_date"] < timezone.localdate():
            raise forms.ValidationError("Start date cannot be in the past.")
        if data["end_date"] < data["start_date"]:
            raise forms.ValidationError("End date must be after start date.")
        if data["end_date"] - data["start_date"] > timedelta(days=31):
            raise forms.ValidationError("Generate at most 31 days at a time.")
        if data["end_time"] <= data["start_time"]:
            raise forms.ValidationError("End time must be after start time.")
        return data


class LeaveForm(forms.ModelForm):
    class Meta:
        model = DoctorLeave
        fields = ("start_date", "end_date", "reason")
        widgets = {"start_date": DATE, "end_date": DATE}

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        if data["start_date"] < timezone.localdate():
            raise forms.ValidationError("Leave cannot start in the past.")
        if data["end_date"] < data["start_date"]:
            raise forms.ValidationError("End date must be on or after start date.")
        return data


class CompletionForm(forms.ModelForm):
    follow_up_slot = forms.ModelChoiceField(
        queryset=TimeSlot.objects.none(), required=False, label="Book follow-up visit (optional)")
    # bill extras (the consultation fee itself comes from the doctor profile / camp)
    extra_description = forms.CharField(max_length=200, required=False, label="Extra charges: description",
                                        help_text="e.g. ECG, dressing, injection")
    extra_amount = forms.DecimalField(min_value=0, max_digits=8, decimal_places=2, required=False, initial=0,
                                      label="Extra charges: amount (Rs.)")
    mark_paid = forms.BooleanField(required=False, label="Payment received")
    payment_mode = forms.ChoiceField(choices=[("", "---------")] + Bill.MODE_CHOICES, required=False)

    class Meta:
        model = MedicalRecord
        fields = ("diagnosis", "notes", "prescription", "file")
        widgets = {"notes": forms.Textarea(attrs={"rows": 3}), "prescription": forms.Textarea(attrs={"rows": 3})}

    def __init__(self, *args, doctor=None, bill=None, **kwargs):
        super().__init__(*args, **kwargs)
        now = timezone.localtime()
        if doctor is not None:
            self.fields["follow_up_slot"].queryset = TimeSlot.objects.filter(
                doctor=doctor, is_booked=False, is_blocked=False, camp__isnull=True,
                date__gte=now.date()).order_by("date", "start_time")
        self.fields["follow_up_slot"].label_from_instance = lambda s: f"{s.date:%a %d %b %Y}, {s.start_time:%I:%M %p}"
        if bill is not None:
            self.fields["extra_description"].initial = bill.extra_description
            self.fields["extra_amount"].initial = bill.extra_amount
            self.fields["mark_paid"].initial = bill.is_paid
            self.fields["payment_mode"].initial = bill.payment_mode

    def clean_extra_amount(self):
        return self.cleaned_data.get("extra_amount") or 0

    def clean(self):
        data = super().clean()
        if data.get("mark_paid") and not data.get("payment_mode"):
            self.add_error("payment_mode", "Choose how the payment was received.")
        return data


class VitalsForm(forms.ModelForm):
    """Blood pressure, sugar and weight. Doctors may leave it empty; patients must enter something."""

    class Meta:
        model = Vitals
        fields = ("recorded_on", "systolic", "diastolic", "sugar", "sugar_context", "weight")
        widgets = {"recorded_on": DATE}

    def __init__(self, *args, require_any=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.require_any = require_any
        self.fields["systolic"].label = "BP upper (systolic)"
        self.fields["diastolic"].label = "BP lower (diastolic)"
        self.fields["sugar"].label = "Blood sugar (mg/dL)"
        self.fields["weight"].label = "Weight (kg)"
        self.fields["recorded_on"].required = False

    def has_values(self):
        d = self.cleaned_data
        return any(d.get(f) not in (None, "") for f in ("systolic", "diastolic", "sugar", "weight"))

    def clean(self):
        data = super().clean()
        if self.errors:
            return data
        if not data.get("recorded_on"):
            data["recorded_on"] = timezone.localdate()
        if data["recorded_on"] > timezone.localdate():
            raise forms.ValidationError("The reading date cannot be in the future.")
        sys_v, dia_v = data.get("systolic"), data.get("diastolic")
        if (sys_v is None) != (dia_v is None):
            raise forms.ValidationError("Enter both blood pressure numbers (upper and lower) together.")
        if sys_v is not None and dia_v >= sys_v:
            raise forms.ValidationError("The upper BP number must be higher than the lower one.")
        if self.require_any and not self.has_values():
            raise forms.ValidationError("Enter at least one reading.")
        return data


class HistoryEntryForm(forms.ModelForm):
    class Meta:
        model = HistoryEntry
        fields = ("kind", "title", "detail", "year", "is_current", "shared_with_doctors")
        labels = {"shared_with_doctors": "Doctors can see this", "is_current": "Ongoing / currently taking"}

    def clean_year(self):
        year = self.cleaned_data.get("year")
        if year is not None and not (1900 <= year <= timezone.localdate().year):
            raise forms.ValidationError("Enter a valid year.")
        return year


class ReviewForm(forms.ModelForm):
    rating = forms.ChoiceField(choices=[(i, f"{i} star{'s' if i > 1 else ''}") for i in range(5, 0, -1)])

    class Meta:
        model = Review
        fields = ("rating", "comment")
        widgets = {"comment": forms.Textarea(attrs={"rows": 3})}

    def clean_rating(self):
        return int(self.cleaned_data["rating"])
