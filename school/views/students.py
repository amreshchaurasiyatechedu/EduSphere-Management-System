from django.contrib import messages
from django.db import transaction
from django.db.models.deletion import ProtectedError
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render

from apps.operations.services import record_activity
from ..access import accessible_students, is_school_admin
from ..decorators import roles_required
from ..forms import StudentForm
from ..models import Student, User
from ..view_helpers import (
    ACADEMIC_ROLES,
    ADMIN_ROLES,
    FINANCE_ROLES,
    PORTAL_ROLES,
    maybe_issue_profile_digital_id,
    page_for_request,
)


@roles_required(*ACADEMIC_ROLES)
def student_list(request):
    students = accessible_students(request.user)
    query = request.GET.get("q", "").strip()
    status = request.GET.get("status", "").strip()
    if query:
        students = students.filter(
            Q(admission_number__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(guardian_name__icontains=query)
        )
    if status in Student.Status.values:
        students = students.filter(status=status)
    return render(
        request,
        "school/student_list.html",
        {
            "page_obj": page_for_request(request, students),
            "query": query,
            "selected_status": status,
            "can_manage_students": is_school_admin(request.user),
        },
    )


@roles_required(*ADMIN_ROLES)
def student_create(request):
    form = StudentForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            student = form.save()
            record_activity(actor=request.user, action="student.created", instance=student)
            maybe_issue_profile_digital_id(request, student)
        messages.success(request, f"{student.full_name} was added to the student register.")
        return redirect("student_detail", pk=student.pk)
    return render(
        request,
        "school/form.html",
        {"form": form, "title": "Add student", "eyebrow": "Student register", "cancel_url": "students"},
    )


@roles_required(*ADMIN_ROLES)
def student_edit(request, pk):
    student = get_object_or_404(Student, pk=pk)
    form = StudentForm(request.POST or None, request.FILES or None, instance=student)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            student = form.save()
            record_activity(actor=request.user, action="student.updated", instance=student)
            maybe_issue_profile_digital_id(request, student)
        messages.success(request, f"{student.full_name}’s profile was updated.")
        return redirect("student_detail", pk=student.pk)
    return render(
        request,
        "school/form.html",
        {
            "form": form,
            "title": "Edit student",
            "eyebrow": "Student register",
            "cancel_url": "student_detail",
            "cancel_pk": student.pk,
        },
    )


@roles_required(*ADMIN_ROLES)
def student_delete(request, pk):
    student = get_object_or_404(Student, pk=pk)
    if request.method != "POST":
        return render(
            request,
            "school/confirm_delete.html",
            {
                "object": student,
                "object_type": "student record",
                "cancel_url": "student_detail",
                "cancel_pk": student.pk,
            },
        )
    try:
        with transaction.atomic():
            record_activity(
                actor=request.user,
                action="student.deleted",
                instance=student,
                description="Student record deleted by an authorized administrator.",
            )
            student.delete()
    except ProtectedError:
        messages.error(request, "This student has academic or financial records and cannot be deleted.")
        return redirect("student_detail", pk=student.pk)
    messages.success(request, "The student record was deleted.")
    return redirect("students")


@roles_required(*ACADEMIC_ROLES, *PORTAL_ROLES)
def student_detail(request, pk):
    student = get_object_or_404(accessible_students(request.user), pk=pk)
    payments = student.fee_payments.all()[:5]
    can_view_fees = request.user.role in (*FINANCE_ROLES, *PORTAL_ROLES) or is_school_admin(request.user)
    return render(
        request,
        "school/student_detail.html",
        {
            "student": student,
            "payments": payments if can_view_fees else [],
            "can_view_fees": can_view_fees,
            "can_edit": is_school_admin(request.user),
            "is_portal_user": request.user.role in PORTAL_ROLES,
        },
    )


@roles_required(*ACADEMIC_ROLES, *PORTAL_ROLES)
def student_photo(request, pk):
    student = get_object_or_404(accessible_students(request.user), pk=pk)
    if not student.photo:
        raise Http404
    content_types = {
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp",
    }
    extension = student.photo.name.rsplit(".", 1)[-1].lower()
    response = FileResponse(
        student.photo.open("rb"),
        content_type=content_types.get(extension, "application/octet-stream"),
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response
