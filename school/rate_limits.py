import hashlib
import hmac
from datetime import timedelta
from math import ceil

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from .models import LoginThrottle


@transaction.atomic
def consume_digital_id_verification_request(request):
    now = timezone.now()
    window_seconds = max(1, settings.DIGITAL_ID_VERIFY_WINDOW)
    max_requests = max(1, settings.DIGITAL_ID_VERIFY_MAX_REQUESTS)
    remote_addr = request.META.get("REMOTE_ADDR", "unknown")
    key = hmac.new(
        settings.SECRET_KEY.encode(),
        f"digital-id-verification:{remote_addr}".encode(),
        hashlib.sha256,
    ).hexdigest()
    attempt, _ = LoginThrottle.objects.select_for_update().get_or_create(
        key=key,
        defaults={"failures": 0, "window_started_at": now},
    )

    if attempt.locked_until and attempt.locked_until > now:
        return False, max(1, ceil((attempt.locked_until - now).total_seconds()))

    window_start = now - timedelta(seconds=window_seconds)
    if attempt.window_started_at <= window_start:
        attempt.failures = 0
        attempt.window_started_at = now
        attempt.locked_until = None

    if attempt.failures >= max_requests:
        attempt.locked_until = attempt.window_started_at + timedelta(seconds=window_seconds)
        attempt.save(update_fields=["failures", "window_started_at", "locked_until"])
        return False, max(1, ceil((attempt.locked_until - now).total_seconds()))

    attempt.failures += 1
    attempt.save(update_fields=["failures", "window_started_at", "locked_until"])
    return True, 0
