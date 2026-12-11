from django import forms

from .models import MedicineReminder


class ReminderForm(forms.ModelForm):
    class Meta:
        model = MedicineReminder
        fields = ("kind", "name", "dosage", "time")
        widgets = {"time": forms.TimeInput(attrs={"type": "time"}, format="%H:%M")}
