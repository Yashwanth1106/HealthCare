from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from core.constants import CATEGORY_CHOICES

from .forms import ReminderForm
from .models import Bookmark, HealthArticle, HealthCamp, HealthEvent, MedicineReminder, Myth
from .quizzes import QUIZZES, score_quiz


# ------------------------------------------------------------------ articles
def article_list(request):
    articles = HealthArticle.objects.filter(is_published=True)
    category = request.GET.get("category", "")
    q = request.GET.get("q", "").strip()
    if category:
        articles = articles.filter(category=category)
    if q:
        articles = articles.filter(Q(title__icontains=q) | Q(summary__icontains=q) | Q(content__icontains=q))
    return render(request, "awareness/article_list.html", {
        "articles": articles, "categories": CATEGORY_CHOICES, "category": category, "q": q})


def article_detail(request, pk):
    article = get_object_or_404(HealthArticle, pk=pk, is_published=True)
    bookmarked = request.user.is_authenticated and Bookmark.objects.filter(user=request.user, article=article).exists()
    related = HealthArticle.objects.filter(is_published=True, category=article.category).exclude(pk=pk)[:3]
    share_text = f"{article.title} - {request.build_absolute_uri()}"
    return render(request, "awareness/article_detail.html", {
        "article": article, "bookmarked": bookmarked, "related": related, "share_text": share_text})


@login_required
@require_POST
def toggle_bookmark(request, pk):
    article = get_object_or_404(HealthArticle, pk=pk)
    bookmark, created = Bookmark.objects.get_or_create(user=request.user, article=article)
    if not created:
        bookmark.delete()
        messages.info(request, "Bookmark removed.")
    else:
        messages.success(request, "Article bookmarked.")
    return redirect("awareness:article_detail", pk=pk)


@login_required
def bookmarks(request):
    items = Bookmark.objects.filter(user=request.user).select_related("article")
    return render(request, "awareness/bookmarks.html", {"items": items})


@login_required
def feed(request):
    """Personalised feed: scores articles by the user's interests and age group."""
    user = request.user
    interests = set(user.interest_list)
    scored = []
    for art in HealthArticle.objects.filter(is_published=True):
        score = 0
        reasons = []
        if art.category in interests:
            score += 2
            reasons.append("matches your interests")
        if art.age_group == user.age_group:
            score += 2
            reasons.append("for your age group")
        elif art.age_group == "all":
            score += 1
        scored.append((score, art.created_at, art, ", ".join(reasons)))
    scored.sort(key=lambda s: (s[0], s[1]), reverse=True)
    items = [{"article": a, "reason": r} for _, _, a, r in scored[:12]]
    return render(request, "awareness/feed.html", {"items": items, "interests": user.interest_list, "age_group": user.age_group})


# ------------------------------------------------------------------ calendar, myths, camps
def health_calendar(request):
    today = date.today()
    events = list(HealthEvent.objects.select_related("article"))
    by_month = {}
    for ev in events:
        by_month.setdefault(ev.month, []).append(ev)
    months = [(m, date(2000, m, 1).strftime("%B"), by_month.get(m, [])) for m in range(1, 13)]
    upcoming = None
    candidates = []
    for ev in events:
        try:
            when = date(today.year, ev.month, ev.day)
        except ValueError:
            continue
        if when < today:
            when = date(today.year + 1, ev.month, ev.day)
        candidates.append((when, ev))
    if candidates:
        upcoming = min(candidates, key=lambda c: c[0])
    return render(request, "awareness/calendar.html", {"months": months, "upcoming": upcoming, "this_month": today.month})


def myths(request):
    category = request.GET.get("category", "")
    items = Myth.objects.all()
    if category:
        items = items.filter(category=category)
    return render(request, "awareness/myths.html", {"items": items, "categories": CATEGORY_CHOICES, "category": category})


def camps(request):
    area = request.GET.get("area", "").strip()
    items = HealthCamp.objects.filter(date__gte=timezone.localdate())
    if area:
        items = items.filter(Q(area__icontains=area) | Q(venue__icontains=area))
    return render(request, "awareness/camps.html", {"items": items, "area": area})


# ------------------------------------------------------------------ quizzes
def quiz_list(request):
    return render(request, "awareness/quiz_list.html", {"quizzes": QUIZZES.items()})


def quiz_take(request, slug):
    quiz = QUIZZES.get(slug)
    if quiz is None:
        return redirect("awareness:quiz_list")
    result = None
    if request.method == "POST":
        try:
            answers = [int(request.POST.get(f"q{i}", "")) for i in range(len(quiz["questions"]))]
            for question, idx in zip(quiz["questions"], answers):
                question["options"][idx]
        except (ValueError, IndexError):
            messages.error(request, "Please answer every question.")
        else:
            score, maximum, label, advice = score_quiz(slug, answers)
            result = {"score": score, "max": maximum, "label": label, "advice": advice,
                      "specialization": quiz.get("specialization")}
    return render(request, "awareness/quiz_take.html", {"quiz": quiz, "slug": slug, "result": result})


# ------------------------------------------------------------------ calculators
def tools(request):
    out = {}
    if request.method == "POST":
        which = request.POST.get("tool")
        try:
            weight = float(request.POST.get("weight") or 0)
            height = float(request.POST.get("height") or 0)
            age = int(request.POST.get("age", 0) or 0)
            minutes = float(request.POST.get("exercise", 0) or 0)
            if weight <= 0 or weight > 400:
                raise ValueError
            if which in ("bmi", "calorie") and not 50 <= height <= 250:
                raise ValueError
            if which == "calorie" and not 1 <= age <= 120:
                raise ValueError
        except ValueError:
            messages.error(request, "Please enter valid numbers.")
        else:
            if which == "bmi":
                bmi = weight / ((height / 100) ** 2)
                if bmi < 18.5:
                    cat = "Underweight"
                elif bmi < 25:
                    cat = "Healthy weight"
                elif bmi < 30:
                    cat = "Overweight"
                else:
                    cat = "Obese"
                out["bmi"] = {"value": round(bmi, 1), "category": cat}
            elif which == "calorie":
                gender = request.POST.get("gender", "M")
                bmr = 10 * weight + 6.25 * height - 5 * age + (5 if gender == "M" else -161)
                levels = [("Sedentary", 1.2), ("Lightly active", 1.375), ("Moderately active", 1.55), ("Very active", 1.725)]
                out["calorie"] = {"bmr": round(bmr), "levels": [(n, round(bmr * f)) for n, f in levels]}
            elif which == "water":
                litres = (weight * 35 + (minutes / 30) * 350) / 1000
                out["water"] = {"litres": round(litres, 1), "glasses": round(litres * 1000 / 250)}
    return render(request, "awareness/tools.html", {"out": out, "post": request.POST})


# ------------------------------------------------------------------ reminders
@login_required
def reminders(request):
    form = ReminderForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        rem = form.save(commit=False)
        rem.user = request.user
        rem.save()
        messages.success(request, "Reminder added.")
        return redirect("awareness:reminders")
    return render(request, "awareness/reminders.html", {
        "form": form, "items": request.user.medicine_reminders.all()})


@login_required
@require_POST
def reminder_delete(request, pk):
    get_object_or_404(MedicineReminder, pk=pk, user=request.user).delete()
    messages.info(request, "Reminder deleted.")
    return redirect("awareness:reminders")


@login_required
@require_POST
def reminder_toggle(request, pk):
    rem = get_object_or_404(MedicineReminder, pk=pk, user=request.user)
    rem.active = not rem.active
    rem.save(update_fields=["active"])
    return redirect("awareness:reminders")
