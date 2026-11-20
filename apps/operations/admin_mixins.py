from django.contrib import admin

from .services import record_activity


class AuditedAdminMixin:
    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        record_activity(
            actor=request.user,
            action=f"admin.{obj._meta.label_lower}.{'updated' if change else 'created'}",
            instance=obj,
        )

    def delete_model(self, request, obj):
        record_activity(
            actor=request.user,
            action=f"admin.{obj._meta.label_lower}.deleted",
            instance=obj,
        )
        super().delete_model(request, obj)

    def delete_queryset(self, request, queryset):
        for obj in queryset.iterator():
            record_activity(
                actor=request.user,
                action=f"admin.{obj._meta.label_lower}.deleted",
                instance=obj,
            )
        super().delete_queryset(request, queryset)
