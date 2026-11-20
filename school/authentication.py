import hashlib
import hmac
import logging
from datetime import timedelta

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.forms import AuthenticationForm
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.operations.models import ActivityLog

from .models import LoginThrottle

logger = logging.getLogger(__name__)


class EmailOrUsernameBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        identifier = username or kwargs.get("email")
        if not identifier or not password:
            return None

        UserModel = get_user_model()
        user = UserModel._default_manager.filter(username__iexact=identifier).first()
        if user is None:
            user = UserModel._default_manager.filter(email__iexact=identifier).first()

        if user is None:
            UserModel().set_password(password)
            return None
        if user.check_password(password) and self.user_can_authenticate(user):
            return user
        return None


class EmailOrUsernameAuthenticationForm(AuthenticationForm):
    def __init__(self, request=None, *args, **kwargs):
        super().__init__(request, *args, **kwargs)
        self.fields["username"].label = "Username or official email"
        self.fields["username"].widget.attrs.update(
            {"class": "form-input", "autocomplete": "username"}
        )
        self.fields["password"].widget.attrs.update(
            {"class": "form-input", "autocomplete": "current-password"}
        )

    def clean(self):
        identifier = self.data.get("username", "").strip()
        password = self.data.get("password", "")
        if identifier and password and login_is_throttled(identifier, self.request):
            raise ValidationError(
                "Too many unsuccessful sign-in attempts. Try again in 15 minutes."
            )

        try:
            cleaned_data = super().clean()
        except ValidationError:
            if identifier and password:
                record_failed_login(identifier, self.request)
            raise

        clear_identifier_failures(identifier, self.request)
        return cleaned_data


def _throttle_keys(identifier, request):
    normalized_identifier = identifier.casefold().strip()
    remote_addr = request.META.get("REMOTE_ADDR", "")
    values = [("identity", normalized_identifier)]
    if remote_addr:
        values.append(("ip", remote_addr))
    return [
        hmac.new(
            settings.SECRET_KEY.encode(),
            f"login:{kind}:{value}".encode(),
            hashlib.sha256,
        ).hexdigest()
        for kind, value in values
    ]


def login_is_throttled(identifier, request):
    now = timezone.now()
    window_start = now - timedelta(seconds=settings.LOGIN_THROTTLE_WINDOW)
    keys = _throttle_keys(identifier, request)
    identity_locked = LoginThrottle.objects.filter(
        key=keys[0],
        failures__gte=settings.LOGIN_THROTTLE_IDENTITY_ATTEMPTS,
        window_started_at__gt=window_start,
        locked_until__gt=now,
    ).exists()
    if identity_locked or len(keys) == 1:
        return identity_locked
    return LoginThrottle.objects.filter(
        key=keys[1],
        failures__gte=settings.LOGIN_THROTTLE_IP_ATTEMPTS,
        window_started_at__gt=window_start,
        locked_until__gt=now,
    ).exists()


def record_failed_login(identifier, request):
    now = timezone.now()
    window_start = now - timedelta(seconds=settings.LOGIN_THROTTLE_WINDOW)
    keys = _throttle_keys(identifier, request)
    with transaction.atomic():
        for index, key in enumerate(keys):
            limit = (
                settings.LOGIN_THROTTLE_IDENTITY_ATTEMPTS
                if index == 0
                else settings.LOGIN_THROTTLE_IP_ATTEMPTS
            )
            attempt, created = LoginThrottle.objects.select_for_update().get_or_create(
                key=key,
                defaults={"failures": 0, "window_started_at": now},
            )
            if not created and attempt.window_started_at <= window_start:
                attempt.failures = 0
                attempt.window_started_at = now
                attempt.locked_until = None
            attempt.failures += 1
            if attempt.failures >= limit:
                attempt.locked_until = now + timedelta(
                    seconds=settings.LOGIN_THROTTLE_WINDOW
                )
            attempt.save(update_fields=["failures", "window_started_at", "locked_until"])

        identifier_fingerprint = hashlib.sha256(
            identifier.casefold().strip().encode()
        ).hexdigest()[:16]
        ActivityLog.objects.create(
            action="auth.login_failed",
            object_type="school.User",
            description="A sign-in attempt failed.",
            metadata={
                "identifier_fingerprint": identifier_fingerprint,
                "remote_addr": request.META.get("REMOTE_ADDR", ""),
            },
        )
    logger.warning("EduSphere sign-in failed from %s", request.META.get("REMOTE_ADDR", "unknown"))


def clear_identifier_failures(identifier, request):
    LoginThrottle.objects.filter(key=_throttle_keys(identifier, request)[0]).delete()
