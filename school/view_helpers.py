from calendar import monthrange
from datetime import date

from django.contrib import messages
from django.core.paginator import Paginator

from apps.operations.services import record_activity

from .id_cards import ensure_digital_id_for_profile
from .models import User


ADMIN_ROLES = (User.Role.SCHOOL_ADMIN,)
ACADEMIC_ROLES = (*ADMIN_ROLES, User.Role.TEACHER)
FINANCE_ROLES = (*ADMIN_ROLES, User.Role.ACCOUNTANT)
PORTAL_ROLES = (User.Role.STUDENT, User.Role.PARENT)


def page_for_request(request, queryset, per_page=20):
    return Paginator(queryset, per_page).get_page(request.GET.get("page"))


def month_windows(today, count=6):
    current = today.year * 12 + today.month - 1
    for offset in range(count - 1, -1, -1):
        absolute_month = current - offset
        year, zero_month = divmod(absolute_month, 12)
        month = zero_month + 1
        yield date(year, month, 1), date(year, month, monthrange(year, month)[1])


def maybe_issue_profile_digital_id(request, profile):
    card, created, reason = ensure_digital_id_for_profile(profile, issued_by=request.user)
    if created:
        record_activity(
            actor=request.user,
            action="digital_id.issued",
            instance=card,
            description="Digital ID issued automatically after a linked profile was completed.",
        )
        messages.success(request, "A digital ID was generated for the linked profile.")
    elif reason == "unlinked":
        messages.info(request, "A digital ID will be generated after an active login account is linked.")
    elif reason == "session_unavailable":
        messages.info(request, "A digital ID can be generated after a current academic session is configured.")
    elif reason == "inactive_or_incomplete":
        messages.info(request, "A digital ID requires an active account and complete profile information.")
    return card, created, reason
