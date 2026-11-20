from django.urls import path

from . import views

app_name = "academics"

urlpatterns = [
    path("", views.academics_index, name="index"),
    path("sessions/", views.session_list, name="session_list"),
    path("sessions/add/", views.session_create, name="session_create"),
    path("sessions/<int:pk>/edit/", views.session_edit, name="session_edit"),
    path("sessions/<int:pk>/delete/", views.session_delete, name="session_delete"),
    path("classes/", views.classroom_list, name="classroom_list"),
    path("classes/add/", views.classroom_create, name="classroom_create"),
    path("classes/<int:pk>/edit/", views.classroom_edit, name="classroom_edit"),
    path("classes/<int:pk>/delete/", views.classroom_delete, name="classroom_delete"),
    path("subjects/", views.subject_list, name="subject_list"),
    path("subjects/add/", views.subject_create, name="subject_create"),
    path("subjects/<int:pk>/edit/", views.subject_edit, name="subject_edit"),
    path("subjects/<int:pk>/delete/", views.subject_delete, name="subject_delete"),
    path("sections/", views.section_list, name="section_list"),
    path("sections/add/", views.section_create, name="section_create"),
    path("sections/<int:pk>/edit/", views.section_edit, name="section_edit"),
    path("sections/<int:pk>/delete/", views.section_delete, name="section_delete"),
    path("enrollments/", views.enrollment_list, name="enrollment_list"),
    path("enrollments/add/", views.enrollment_create, name="enrollment_create"),
    path("enrollments/<int:pk>/edit/", views.enrollment_edit, name="enrollment_edit"),
    path("enrollments/<int:pk>/delete/", views.enrollment_delete, name="enrollment_delete"),
    path("examinations/", views.examination_list, name="examination_list"),
    path("examinations/add/", views.examination_create, name="examination_create"),
    path("examinations/<int:pk>/edit/", views.examination_edit, name="examination_edit"),
    path("examinations/<int:pk>/delete/", views.examination_delete, name="examination_delete"),
    path("timetable/", views.timetable_list, name="timetable_list"),
    path("timetable/add/", views.timetable_create, name="timetable_create"),
    path("timetable/<int:pk>/edit/", views.timetable_edit, name="timetable_edit"),
    path("timetable/<int:pk>/delete/", views.timetable_delete, name="timetable_delete"),
]
