from django.contrib import admin

from apps.operations.admin_mixins import AuditedAdminMixin

from .models import (
    AcademicSession,
    ClassRoom,
    Enrollment,
    ExamSchedule,
    Examination,
    Result,
    Room,
    Section,
    Subject,
    SubjectAssignment,
    Timetable,
)


@admin.register(AcademicSession)
class AcademicSessionAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("name", "start_date", "end_date", "is_current")
    list_filter = ("is_current",)
    search_fields = ("name",)


@admin.register(ClassRoom)
class ClassRoomAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("name", "session", "capacity")
    list_filter = ("session",)
    search_fields = ("name", "session__name")


@admin.register(Section)
class SectionAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("classroom", "name", "class_teacher", "capacity")
    list_filter = ("classroom__session", "classroom")
    search_fields = ("classroom__name", "name", "class_teacher__staff__first_name")
    autocomplete_fields = ("class_teacher",)


@admin.register(Enrollment)
class EnrollmentAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("student", "section", "enrolled_on", "status")
    list_filter = ("status", "section__classroom__session", "section")
    search_fields = ("student__admission_number", "student__first_name", "student__last_name")
    autocomplete_fields = ("student",)


@admin.register(Subject)
class SubjectAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("code", "name", "is_active")
    list_filter = ("is_active",)
    search_fields = ("code", "name")


@admin.register(SubjectAssignment)
class SubjectAssignmentAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("teacher", "section", "subject")
    list_filter = ("section__classroom__session", "section", "subject")
    search_fields = ("teacher__staff__first_name", "teacher__staff__last_name", "subject__name")
    autocomplete_fields = ("teacher",)


@admin.register(Examination)
class ExaminationAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("name", "session", "starts_on", "ends_on", "status")
    list_filter = ("session", "status")
    search_fields = ("name",)


@admin.register(ExamSchedule)
class ExamScheduleAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("examination", "section", "subject", "scheduled_at", "maximum_marks")
    list_filter = ("examination__session", "section", "subject")
    autocomplete_fields = ("section", "subject", "room")


@admin.register(Result)
class ResultAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("student", "exam_schedule", "marks_obtained", "grade", "is_published")
    list_filter = ("is_published", "exam_schedule__examination")
    search_fields = ("student__admission_number", "student__first_name", "student__last_name")
    autocomplete_fields = ("student",)


@admin.register(Room)
class RoomAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("name", "building", "capacity")
    search_fields = ("name", "building")


@admin.register(Timetable)
class TimetableAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("section", "weekday", "starts_at", "ends_at", "subject", "teacher", "room", "is_active")
    list_filter = ("weekday", "is_active", "section__classroom__session", "section")
    autocomplete_fields = ("section", "teacher", "subject", "room")
