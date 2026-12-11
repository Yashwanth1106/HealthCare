from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from .decorators import patient_required
from .forms import DependentForm, DoctorRegisterForm, PatientRegisterForm, ProfileForm
from .models import Dependent


def register_patient(request):
    if request.user.is_authenticated:
        return redirect("core:home")
    form = PatientRegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, _("Welcome! Your patient account is ready."))
        return redirect("core:home")
    return render(request, "accounts/register.html", {"form": form, "kind": "patient"})


def register_doctor(request):
    if request.user.is_authenticated:
        return redirect("core:home")
    form = DoctorRegisterForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Registration received. An admin will verify your licence before your profile goes live. You can log in meanwhile."))
        return redirect("accounts:login")
    return render(request, "accounts/register.html", {"form": form, "kind": "doctor"})


@login_required
def profile(request):
    form = ProfileForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _("Profile updated."))
        return redirect("accounts:profile")
    dep_form = DependentForm()
    return render(request, "accounts/profile.html", {
        "form": form, "dep_form": dep_form,
        "dependents": request.user.dependents.all() if request.user.is_patient else [],
    })


@patient_required
@require_POST
def dependent_add(request):
    form = DependentForm(request.POST)
    if form.is_valid():
        dep = form.save(commit=False)
        dep.owner = request.user
        dep.save()
        messages.success(request, _("Family member added."))
    else:
        messages.error(request, _("Please check the family member details."))
    return redirect("accounts:profile")


@patient_required
@require_POST
def dependent_delete(request, pk):
    get_object_or_404(Dependent, pk=pk, owner=request.user).delete()
    messages.info(request, _("Family member removed."))
    return redirect("accounts:profile")
