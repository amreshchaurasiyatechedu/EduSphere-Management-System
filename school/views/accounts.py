import logging
import secrets
import smtplib

from django.conf import settings
from django.contrib import messages
from django.contrib.auth.forms import PasswordResetForm
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db import IntegrityError
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.core.mail import send_mail
from django.views.decorators.http import require_POST
from django.shortcuts import get_object_or_404, redirect, render

from apps.operations.services import record_activity

from ..decorators import roles_required
from ..forms import AccountCreateForm, AccountEditForm
from ..models import Employee, Student, Teacher, User
from ..view_helpers import ADMIN_ROLES, maybe_issue_profile_digital_id, page_for_request

logger = logging.getLogger(__name__)


@roles_required(*ADMIN_ROLES)
def account_list(request):
    accounts = User.objects.filter(
        role__in=[
            User.Role.STUDENT,
            User.Role.TEACHER,
            User.Role.STAFF,
        ]
    ).select_related("student_profile", "employee_profile")
    query = request.GET.get("q", "").strip()
    if query:
        accounts = accounts.filter(
            Q(username__icontains=query)
            | Q(email__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
        )
    role = request.GET.get("role", "").strip()
    if role in {User.Role.STUDENT, User.Role.TEACHER, User.Role.STAFF}:
        accounts = accounts.filter(role=role)
    accounts = accounts.order_by("last_name", "first_name", "username")
    return render(
        request,
        "school/account_list.html",
        {
            "page_obj": page_for_request(request, accounts),
            "query": query,
            "selected_role": role,
        },
    )


@roles_required(*ADMIN_ROLES)
def account_create(request):
    form = AccountCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                account = form.save(commit=False)
                temporary_password = secrets.token_urlsafe(24)
                account.set_password(temporary_password)
                account.must_change_password = True
                account.save()

                profile_type = form.cleaned_data["profile_type"]
                if profile_type == "student":
                    profile = form.cleaned_data["student_profile"]
                    profile.user = account
                    profile.save(update_fields=["user", "updated_at"])
                elif profile_type == "teacher":
                    profile = form.cleaned_data["teacher_profile"]
                    profile.staff.user = account
                    profile.staff.save(update_fields=["user", "updated_at"])
                else:
                    profile = form.cleaned_data["staff_profile"]
                    profile.user = account
                    profile.save(update_fields=["user", "updated_at"])
                maybe_issue_profile_digital_id(request, profile)

                record_activity(
                    actor=request.user,
                    action="account.created",
                    instance=account,
                    description=f"{profile_type.title()} login account created.",
                )
        except (ValidationError, IntegrityError) as error:
            form.add_error(None, error if isinstance(error, ValidationError) else "The account could not be created because of a duplicate or linked profile.")
            return render(
                request,
                "school/form.html",
                {
                    "form": form,
                    "title": "Create login account",
                    "eyebrow": "Central account management",
                    "cancel_url": "account_list",
                },
            )

        try:
            sent = send_mail(
                "Your EduSphere account credentials",
                (
                    f"Hello {account.get_full_name() or account.username},\n\n"
                    "Your EduSphere account is ready.\n"
                    f"Username: {account.username}\n"
                    f"Temporary password: {temporary_password}\n\n"
                    "Sign in using your username or institutional email. You must change "
                    "this temporary password before you can access your dashboard.\n"
                ),
                settings.DEFAULT_FROM_EMAIL,
                [account.email],
                fail_silently=False,
            )
            if sent != 1:
                raise smtplib.SMTPException("The email backend did not send the message.")
        except (OSError, smtplib.SMTPException):
            logger.exception("Could not deliver initial credentials for account %s", account.pk)
            record_activity(
                actor=request.user,
                action="account.initial_credentials_delivery_failed",
                instance=account,
            )
            messages.error(
                request,
                "The account was created, but its initial credentials could not be emailed. "
                "Use the password-reset action to send a secure link.",
            )
        else:
            messages.success(
                request,
                f"Account created for {account.get_full_name() or account.username}. "
                "Initial credentials were emailed to the account holder.",
            )
        return redirect("account_list")
    return render(
        request,
        "school/form.html",
        {
            "form": form,
            "title": "Create login account",
            "eyebrow": "Central account management",
            "cancel_url": "account_list",
        },
    )


@roles_required(*ADMIN_ROLES)
def account_edit(request, pk):
    account = get_object_or_404(
        User.objects.filter(role__in=[User.Role.STUDENT, User.Role.TEACHER, User.Role.STAFF]),
        pk=pk,
    )
    form = AccountEditForm(request.POST or None, instance=account)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            account = form.save(commit=False)
            account.save()
            profile = Student.objects.filter(user=account).first()
            if profile is None:
                employee = Employee.objects.filter(user=account).first()
                profile = (
                    Teacher.objects.filter(staff=employee).first()
                    if employee and account.role == User.Role.TEACHER
                    else employee
                )
            if profile:
                maybe_issue_profile_digital_id(request, profile)
            record_activity(
                actor=request.user,
                action="account.updated",
                instance=account,
            )
        messages.success(request, f"{account.username} was updated.")
        return redirect("account_list")
    return render(
        request,
        "school/form.html",
        {
            "form": form,
            "title": "Edit login account",
            "eyebrow": "Central account management",
            "cancel_url": "account_list",
        },
    )


@roles_required(*ADMIN_ROLES)
@require_POST
def account_reset_credentials(request, pk):
    account = get_object_or_404(
        User.objects.filter(role__in=[User.Role.STUDENT, User.Role.TEACHER, User.Role.STAFF]),
        pk=pk,
    )
    if not account.email:
        messages.error(request, "Add an institutional email address before resetting credentials.")
        return redirect("account_list")
    if not account.is_active:
        messages.error(request, "Activate this account before sending a password-reset link.")
        return redirect("account_list")

    with transaction.atomic():
        account.set_password(secrets.token_urlsafe(24))
        account.must_change_password = True
        account.save(update_fields=["password", "must_change_password", "updated_at"])
        record_activity(
            actor=request.user,
            action="account.credentials_reset_requested",
            instance=account,
        )

    reset_form = PasswordResetForm({"email": account.email})
    try:
        if not reset_form.is_valid():
            raise ValidationError("A password-reset link could not be prepared for this account.")
        reset_form.save(
            request=request,
            use_https=request.is_secure(),
            subject_template_name="registration/password_reset_subject.txt",
            email_template_name="registration/password_reset_email.txt",
            from_email=settings.DEFAULT_FROM_EMAIL,
        )
    except (OSError, smtplib.SMTPException, ValidationError):
        logger.exception("Could not deliver credential reset link for account %s", account.pk)
        record_activity(
            actor=request.user,
            action="account.credentials_reset_delivery_failed",
            instance=account,
        )
        messages.error(
            request,
            "The old password has been revoked, but the reset email could not be sent. "
            "The account holder can use Forgot your password to recover access.",
        )
    else:
        messages.success(request, f"A secure, expiring reset link was sent to {account.email}.")
    return redirect("account_list")


@roles_required(*ADMIN_ROLES)
def account_delete(request, pk):
    account = get_object_or_404(
        User.objects.filter(role__in=[User.Role.STUDENT, User.Role.TEACHER, User.Role.STAFF]),
        pk=pk,
    )
    if request.method == "POST":
        try:
            with transaction.atomic():
                record_activity(
                    actor=request.user,
                    action="account.deleted",
                    instance=account,
                    description="Login account deleted.",
                )
                account.delete()
        except ProtectedError:
            messages.error(request, "This account is linked to protected records and cannot be deleted.")
            return redirect("account_list")
        messages.success(request, "The login account was deleted.")
        return redirect("account_list")
    return render(
        request,
        "school/confirm_delete.html",
        {
            "object": account,
            "object_type": "login account",
            "cancel_url": "account_list",
        },
    )
