from django.contrib import admin

from .models import Bookmark, HealthArticle, HealthCamp, HealthEvent, MedicineReminder, Myth


@admin.register(HealthArticle)
class HealthArticleAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "age_group", "is_published", "created_at")
    list_filter = ("category", "age_group", "is_published")
    search_fields = ("title", "summary", "content")

    def save_model(self, request, obj, form, change):
        if not obj.author_id:
            obj.author = request.user
        super().save_model(request, obj, form, change)


@admin.register(HealthEvent)
class HealthEventAdmin(admin.ModelAdmin):
    list_display = ("title", "month", "day", "category")


@admin.register(HealthCamp)
class HealthCampAdmin(admin.ModelAdmin):
    list_display = ("title", "area", "venue", "date")
    list_filter = ("area",)


admin.site.register(Myth)
admin.site.register(Bookmark)
admin.site.register(MedicineReminder)
