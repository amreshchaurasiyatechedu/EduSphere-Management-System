from django.contrib import admin

from apps.operations.admin_mixins import AuditedAdminMixin

from .models import Event, Notice, Notification


@admin.register(Notice)
class NoticeAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("title", "target_role", "section", "publish_at", "is_published")
    list_filter = ("is_published", "target_role", "publish_at")
    search_fields = ("title", "body")
    autocomplete_fields = ("section",)


@admin.register(Event)
class EventAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("title", "starts_at", "ends_at", "location", "is_published")
    list_filter = ("is_published", "starts_at")
    search_fields = ("title", "location")


@admin.register(Notification)
class NotificationAdmin(AuditedAdminMixin, admin.ModelAdmin):
    list_display = ("recipient", "message", "notice", "event", "created_at", "read_at")
    list_filter = ("created_at", "read_at")
    search_fields = ("recipient__username", "message")
    autocomplete_fields = ("recipient",)
