from django.contrib import admin

from .admin_mixins import AuditedAdminMixin
from .models import ActivityLog, LeaveApplication


@admin.register(LeaveApplication)
class LeaveApplicationAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("staff", "start_date", "end_date", "status", "reviewed_by")
    list_filter = ("status", "start_date")
    search_fields = ("staff__first_name", "staff__last_name", "staff__employee_id", "reason")
    autocomplete_fields = ("staff", "reviewed_by")


@admin.register(ActivityLog)
class ActivityLogAdmin(admin.ModelAdmin):
    list_display = ("actor", "action", "object_type", "object_id", "created_at")
    list_filter = ("action", "object_type", "created_at")
    search_fields = ("actor__username", "action", "object_type", "object_id", "description")
    readonly_fields = ("actor", "action", "object_type", "object_id", "description", "metadata", "created_at")

    def has_add_permission(self, request):
        return False

    def has_view_permission(self, request, obj=None):
        return request.user.has_perm("operations.view_activitylog")

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
