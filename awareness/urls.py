from django.urls import path

from . import views

app_name = "awareness"

urlpatterns = [
    path("articles/", views.article_list, name="article_list"),
    path("articles/<int:pk>/", views.article_detail, name="article_detail"),
    path("articles/<int:pk>/bookmark/", views.toggle_bookmark, name="toggle_bookmark"),
    path("bookmarks/", views.bookmarks, name="bookmarks"),
    path("feed/", views.feed, name="feed"),
    path("calendar/", views.health_calendar, name="calendar"),
    path("myths/", views.myths, name="myths"),
    path("camps/", views.camps, name="camps"),
    path("quiz/", views.quiz_list, name="quiz_list"),
    path("quiz/<slug:slug>/", views.quiz_take, name="quiz_take"),
    path("tools/", views.tools, name="tools"),
    path("reminders/", views.reminders, name="reminders"),
    path("reminders/<int:pk>/delete/", views.reminder_delete, name="reminder_delete"),
    path("reminders/<int:pk>/toggle/", views.reminder_toggle, name="reminder_toggle"),
]
