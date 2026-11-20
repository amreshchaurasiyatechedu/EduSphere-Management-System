from django.urls import path

from . import views

app_name = "finance"

urlpatterns = [
    path("", views.finance_index, name="index"),
    path("categories/", views.category_list, name="category_list"),
    path("categories/add/", views.category_create, name="category_create"),
    path("categories/<int:pk>/edit/", views.category_edit, name="category_edit"),
    path("categories/<int:pk>/delete/", views.category_delete, name="category_delete"),
    path("structures/", views.structure_list, name="structure_list"),
    path("structures/add/", views.structure_create, name="structure_create"),
    path("structures/<int:pk>/edit/", views.structure_edit, name="structure_edit"),
    path("structures/<int:pk>/delete/", views.structure_delete, name="structure_delete"),
    path("student-fees/", views.student_fee_list, name="student_fee_list"),
    path("student-fees/add/", views.student_fee_create, name="student_fee_create"),
    path("student-fees/<int:pk>/edit/", views.student_fee_edit, name="student_fee_edit"),
    path("student-fees/<int:pk>/delete/", views.student_fee_delete, name="student_fee_delete"),
]
