from django.contrib import admin

from apps.operations.admin_mixins import AuditedAdminMixin

from .models import FeeCategory, FeeStructure, StudentFee


@admin.register(FeeCategory)
class FeeCategoryAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("name", "code", "is_active")
    list_filter = ("is_active",)
    search_fields = ("name", "code")


@admin.register(FeeStructure)
class FeeStructureAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("category", "classroom", "session", "amount", "due_date")
    list_filter = ("session", "classroom", "category")
    search_fields = ("category__name", "classroom__name")
    autocomplete_fields = ("classroom",)


@admin.register(StudentFee)
class StudentFeeAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("student", "fee_structure", "amount_due", "due_date")
    list_filter = ("fee_structure__session", "fee_structure__category")
    search_fields = ("student__admission_number", "student__first_name", "student__last_name")
    autocomplete_fields = ("student",)
