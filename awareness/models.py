from django.conf import settings
from django.db import models

from core.constants import CATEGORY_CHOICES


class HealthArticle(models.Model):
    AGE_CHOICES = [("all", "Everyone"), ("child", "Children"), ("adult", "Adults"), ("senior", "Seniors")]

    title = models.CharField(max_length=200)
    summary = models.CharField(max_length=300)
    content = models.TextField()
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES)
    age_group = models.CharField(max_length=10, choices=AGE_CHOICES, default="all")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="articles")
    is_published = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title

    @property
    def read_minutes(self):
        return max(1, round(len(self.content.split()) / 200))


class Bookmark(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookmarks")
    article = models.ForeignKey(HealthArticle, on_delete=models.CASCADE, related_name="bookmarks")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ("user", "article")
        ordering = ["-created_at"]


class HealthEvent(models.Model):
    """Disease awareness calendar entry (recurs every year)."""

    title = models.CharField(max_length=150)
    month = models.PositiveSmallIntegerField()
    day = models.PositiveSmallIntegerField()
    description = models.CharField(max_length=300, blank=True)
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, blank=True)
    article = models.ForeignKey(HealthArticle, null=True, blank=True, on_delete=models.SET_NULL, related_name="events")

    class Meta:
        ordering = ["month", "day"]

    def __str__(self):
        return f"{self.title} ({self.day}/{self.month})"


class Myth(models.Model):
    myth = models.CharField(max_length=250)
    fact = models.TextField()
    category = models.CharField(max_length=20, choices=CATEGORY_CHOICES, blank=True)

    def __str__(self):
        return self.myth[:60]


class HealthCamp(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    area = models.CharField(max_length=100)
    venue = models.CharField(max_length=200)
    date = models.DateField()
    start_time = models.TimeField(null=True, blank=True)
    contact = models.CharField(max_length=100, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["date"]

    def __str__(self):
        return self.title


class MedicineReminder(models.Model):
    MEDICINE, WATER = "medicine", "water"
    KIND_CHOICES = [(MEDICINE, "Medicine"), (WATER, "Drink water")]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="medicine_reminders")
    kind = models.CharField(max_length=10, choices=KIND_CHOICES, default=MEDICINE)
    name = models.CharField(max_length=100, help_text="Medicine name, or a note such as 'Glass of water'")
    dosage = models.CharField(max_length=60, blank=True)
    time = models.TimeField()
    active = models.BooleanField(default=True)
    last_sent_date = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["time"]

    def __str__(self):
        return f"{self.name} at {self.time:%H:%M}"
