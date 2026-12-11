from django import forms
from django.contrib.auth.forms import UserCreationForm

from appointments.models import DoctorProfile, Specialization
from core.constants import CATEGORY_CHOICES
from core.utils import notify

from .models import Dependent, User


class InterestsMixin(forms.Form):
    interests = forms.MultipleChoiceField(
        choices=CATEGORY_CHOICES, required=False, widget=forms.CheckboxSelectMultiple,
        help_text="Used to personalise your health feed.",
    )

    def clean_interests(self):
        return ",".join(self.cleaned_data.get("interests", []))


class PatientRegisterForm(InterestsMixin, UserCreationForm):
    email = forms.EmailField(required=True)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email", "phone", "age", "gender", "blood_group", "address")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["age"].required = True

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.PATIENT
        user.interests = self.cleaned_data.get("interests", "")
        if commit:
            user.save()
        return user


class DoctorRegisterForm(UserCreationForm):
    email = forms.EmailField(required=True)
    specialization = forms.ModelChoiceField(queryset=Specialization.objects.all())
    experience_years = forms.IntegerField(min_value=0, max_value=60)
    qualification = forms.CharField(max_length=120)
    license_no = forms.CharField(max_length=60, label="Medical licence number")
    fees = forms.DecimalField(min_value=0, max_digits=8, decimal_places=2)
    consult_minutes = forms.IntegerField(min_value=5, max_value=120, initial=15, label="Minutes per consultation")
    bio = forms.CharField(widget=forms.Textarea(attrs={"rows": 3}), required=False)

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "first_name", "last_name", "email", "phone")

    def save(self, commit=True):
        user = super().save(commit=False)
        user.role = User.DOCTOR
        user.save()
        DoctorProfile.objects.create(
            user=user,
            specialization=self.cleaned_data["specialization"],
            experience_years=self.cleaned_data["experience_years"],
            qualification=self.cleaned_data["qualification"],
            license_no=self.cleaned_data["license_no"],
            fees=self.cleaned_data["fees"],
            consult_minutes=self.cleaned_data["consult_minutes"],
            bio=self.cleaned_data["bio"],
            status=DoctorProfile.PENDING,
        )
        for admin in User.objects.filter(role=User.ADMIN, is_active=True):
            notify(admin, f"New doctor registration awaiting verification: {user.display_name}",
                   link="/manage/", send_email=False)
        return user


class ProfileForm(InterestsMixin, forms.ModelForm):
    class Meta:
        model = User
        fields = ("first_name", "last_name", "email", "phone", "age", "gender", "blood_group", "address")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance and self.instance.pk:
            self.fields["interests"].initial = self.instance.interest_list

    def save(self, commit=True):
        user = super().save(commit=False)
        user.interests = self.cleaned_data.get("interests", "")
        if commit:
            user.save()
        return user


class DependentForm(forms.ModelForm):
    class Meta:
        model = Dependent
        fields = ("name", "relation", "age", "gender")
