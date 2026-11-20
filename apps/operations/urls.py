from django.urls import path

from . import views

app_name = "operations"

urlpatterns = [
    path("leave/", views.leave_list, name="leave_list"),
    path("leave/add/", views.leave_create, name="leave_create"),
    path("leave/<int:pk>/edit/", views.leave_edit, name="leave_edit"),
    path("leave/<int:pk>/delete/", views.leave_delete, name="leave_delete"),
]
