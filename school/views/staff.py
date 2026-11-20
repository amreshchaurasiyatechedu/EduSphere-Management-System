from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render

from apps.operations.services import record_activity
from ..decorators import roles_required
from ..forms import EmployeeForm, TeacherForm
from ..models import Employee, Teacher
from ..view_helpers import ADMIN_ROLES, maybe_issue_profile_digital_id, page_for_request


@roles_required(*ADMIN_ROLES)
def staff_list(request):
    staff = Employee.objects.select_related("department")
    query = request.GET.get("q", "").strip()
    if query:
        staff = staff.filter(
            Q(employee_id__icontains=query)
            | Q(first_name__icontains=query)
            | Q(last_name__icontains=query)
            | Q(designation__icontains=query)
            | Q(department__name__icontains=query)
        )
    return render(request, "school/staff_list.html", {"page_obj": page_for_request(request, staff), "query": query})


@roles_required(*ADMIN_ROLES)
def staff_detail(request, pk):
    employee = get_object_or_404(
        Employee.objects.select_related("department", "user"),
        pk=pk,
    )
    return render(
        request,
        "school/person_detail.html",
        {"employee": employee, "teacher": None},
    )


@roles_required(*ADMIN_ROLES)
def staff_create(request):
    form = EmployeeForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            employee = form.save()
            record_activity(actor=request.user, action="staff.created", instance=employee)
            maybe_issue_profile_digital_id(request, employee)
        messages.success(request, f"{employee.first_name} {employee.last_name} was added to staff.")
        return redirect("staff")
    return render(
        request,
        "school/form.html",
        {"form": form, "title": "Add staff member", "eyebrow": "People", "cancel_url": "staff"},
    )


@roles_required(*ADMIN_ROLES)
def staff_edit(request, pk):
    employee = get_object_or_404(Employee, pk=pk)
    form = EmployeeForm(request.POST or None, request.FILES or None, instance=employee)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            employee = form.save()
            record_activity(actor=request.user, action="staff.updated", instance=employee)
            maybe_issue_profile_digital_id(request, employee)
        messages.success(request, f"{employee.first_name} {employee.last_name}’s staff record was updated.")
        return redirect("staff")
    return render(
        request,
        "school/form.html",
        {
            "form": form,
            "title": "Edit staff member",
            "eyebrow": "People",
            "cancel_url": "staff",
        },
    )


@roles_required(*ADMIN_ROLES)
def teacher_list(request):
    teachers = Teacher.objects.select_related("staff", "staff__user", "staff__department")
    query = request.GET.get("q", "").strip()
    if query:
        teachers = teachers.filter(
            Q(staff__employee_id__icontains=query)
            | Q(staff__first_name__icontains=query)
            | Q(staff__last_name__icontains=query)
            | Q(qualification__icontains=query)
            | Q(specialization__icontains=query)
        )
    return render(
        request,
        "school/teacher_list.html",
        {"page_obj": page_for_request(request, teachers), "query": query},
    )


@roles_required(*ADMIN_ROLES)
def teacher_detail(request, pk):
    teacher = get_object_or_404(
        Teacher.objects.select_related("staff__department", "staff__user"),
        pk=pk,
    )
    return render(
        request,
        "school/person_detail.html",
        {"employee": teacher.staff, "teacher": teacher},
    )


@roles_required(*ADMIN_ROLES)
def teacher_create(request):
    form = TeacherForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            teacher = form.save()
            record_activity(actor=request.user, action="teacher.created", instance=teacher)
            maybe_issue_profile_digital_id(request, teacher)
        messages.success(request, f"Teacher profile created for {teacher.staff}.")
        return redirect("teachers")
    return render(
        request,
        "school/form.html",
        {"form": form, "title": "Add teacher profile", "eyebrow": "Teaching team", "cancel_url": "teachers"},
    )


@roles_required(*ADMIN_ROLES)
def teacher_edit(request, pk):
    teacher = get_object_or_404(Teacher.objects.select_related("staff"), pk=pk)
    form = TeacherForm(request.POST or None, request.FILES or None, instance=teacher)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            teacher = form.save()
            record_activity(actor=request.user, action="teacher.updated", instance=teacher)
            maybe_issue_profile_digital_id(request, teacher)
        messages.success(request, f"Teacher profile updated for {teacher.staff}.")
        return redirect("teachers")
    return render(
        request,
        "school/form.html",
        {
            "form": form,
            "title": "Edit teacher profile",
            "eyebrow": "Teaching team",
            "cancel_url": "teachers",
        },
    )


@roles_required(*ADMIN_ROLES)
def teacher_delete(request, pk):
    teacher = get_object_or_404(Teacher.objects.select_related("staff"), pk=pk)
    if request.method != "POST":
        return render(
            request,
            "school/confirm_delete.html",
            {
                "object": teacher,
                "object_type": "teacher profile",
                "cancel_url": "teachers",
            },
        )
    try:
        with transaction.atomic():
            record_activity(
                actor=request.user,
                action="teacher.deleted",
                instance=teacher,
                description="Teacher profile deleted by an authorized administrator.",
            )
            teacher.delete()
    except ProtectedError:
        messages.error(request, "This teacher has timetable or subject assignments and cannot be deleted.")
        return redirect("teachers")
    messages.success(request, "The teacher profile was deleted.")
    return redirect("teachers")


@roles_required(*ADMIN_ROLES)
def staff_photo(request, pk):
    employee = get_object_or_404(Employee, pk=pk)
    if not employee.photo:
        raise Http404
    return _profile_photo_response(employee.photo)


@roles_required(*ADMIN_ROLES)
def teacher_photo(request, pk):
    teacher = get_object_or_404(Teacher.objects.select_related("staff"), pk=pk)
    if not teacher.photo:
        raise Http404
    return _profile_photo_response(teacher.photo)


def _profile_photo_response(photo):
    content_types = {
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp",
    }
    extension = photo.name.rsplit(".", 1)[-1].lower()
    response = FileResponse(
        photo.open("rb"),
        content_type=content_types.get(extension, "application/octet-stream"),
    )
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response
