from .models import ActivityLog


def record_activity(*, actor, action, instance, description="", metadata=None):
    return ActivityLog.objects.create(
        actor=actor,
        action=action,
        object_type=instance._meta.label,
        object_id=str(instance.pk),
        description=description,
        metadata=metadata or {},
    )
