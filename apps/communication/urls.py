from django.urls import path

from . import views

app_name = "communication"

urlpatterns = [
    path("", views.communication_index, name="index"),
    path("notices/", views.notice_list, name="notice_list"),
    path("notices/add/", views.notice_create, name="notice_create"),
    path("notices/<int:pk>/edit/", views.notice_edit, name="notice_edit"),
    path("notices/<int:pk>/delete/", views.notice_delete, name="notice_delete"),
    path("events/", views.event_list, name="event_list"),
    path("events/add/", views.event_create, name="event_create"),
    path("events/<int:pk>/edit/", views.event_edit, name="event_edit"),
    path("events/<int:pk>/delete/", views.event_delete, name="event_delete"),
]
