from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from apps.operations.admin_mixins import AuditedAdminMixin
from .models import (
    Attendance,
    Department,
    Employee,
    FeePayment,
    Parent,
    ParentStudent,
    Student,
    Teacher,
    TeacherGroupAssignment,
    User,
)


@admin.register(User)
class EduSphereUserAdmin(AuditedAdminMixin, UserAdmin):
    fieldsets = UserAdmin.fieldsets + (("EduSphere access", {"fields": ("role",)}),)
    add_fieldsets = UserAdmin.add_fieldsets + (("EduSphere access", {"fields": ("role",)}),)
    list_display = ("username", "email", "first_name", "last_name", "role", "is_active", "is_staff")
    list_filter = ("role", "is_active", "is_staff")


@admin.register(Student)
class StudentAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("admission_number", "first_name", "last_name", "grade", "section", "user", "status")
    list_filter = ("status", "grade")
    search_fields = ("admission_number", "first_name", "last_name", "guardian_name")
    autocomplete_fields = ("user",)


@admin.register(Employee)
class EmployeeAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("employee_id", "first_name", "last_name", "designation", "department", "user", "is_active")
    list_filter = ("is_active", "department")
    search_fields = ("employee_id", "first_name", "last_name", "designation")
    autocomplete_fields = ("user",)


@admin.register(Department)
class DepartmentAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("name", "code", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "code")


@admin.register(Teacher)
class TeacherAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("staff", "qualification", "specialization")
    search_fields = ("staff__first_name", "staff__last_name", "staff__employee_id")
    autocomplete_fields = ("staff",)


@admin.register(Parent)
class ParentAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("user", "phone")
    search_fields = ("user__username", "user__first_name", "user__last_name", "phone")
    autocomplete_fields = ("user",)


@admin.register(Attendance)
class AttendanceAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("student", "date", "status", "marked_by")
    list_filter = ("date", "status")
    search_fields = ("student__first_name", "student__last_name", "student__admission_number")


@admin.register(FeePayment)
class FeePaymentAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("receipt_number", "student", "fee_type", "amount", "payment_date", "method")
    list_filter = ("payment_date", "method", "fee_type")
    search_fields = ("receipt_number", "student__first_name", "student__last_name", "student__admission_number")
    readonly_fields = ("receipt_number", "created_at")


@admin.register(ParentStudent)
class ParentStudentAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("parent", "student", "relationship")
    list_filter = ("relationship",)
    search_fields = ("parent__user__username", "parent__user__first_name", "student__admission_number", "student__first_name")
    autocomplete_fields = ("parent", "student")


@admin.register(TeacherGroupAssignment)
class TeacherGroupAssignmentAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("teacher", "grade", "section")
    list_filter = ("grade", "section")
    search_fields = ("teacher__username", "teacher__first_name", "grade", "section")
    autocomplete_fields = ("teacher",)
