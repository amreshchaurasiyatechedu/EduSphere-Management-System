from django.contrib import messages
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.shortcuts import redirect, render

from ..decorators import roles_required
from ..forms import AttendanceForm
from ..models import Attendance, User
from ..view_helpers import ACADEMIC_ROLES, page_for_request
from ..access import accessible_students
from apps.operations.services import record_activity


@roles_required(*ACADEMIC_ROLES)
def attendance_list(request):
    records = Attendance.objects.select_related("student", "marked_by")
    if request.user.role == User.Role.TEACHER and not request.user.is_superuser:
        records = records.filter(student__in=accessible_students(request.user))
    selected_date = request.GET.get("date", "").strip()
    parsed_date = parse_date(selected_date) if selected_date else None
    if parsed_date:
        records = records.filter(date=parsed_date)
    else:
        selected_date = ""
    selected_status = request.GET.get("status", "").strip()
    if selected_status in Attendance.Status.values:
        records = records.filter(status=selected_status)
    return render(
        request,
        "school/attendance_list.html",
        {
            "page_obj": page_for_request(request, records),
            "selected_date": selected_date,
            "selected_status": selected_status,
            "today": timezone.localdate(),
        },
    )


@roles_required(*ACADEMIC_ROLES)
def attendance_create(request):
    form = AttendanceForm(request.POST or None, user=request.user)
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            record = form.save(commit=False)
            record.marked_by = request.user
            record.save()
            record_activity(actor=request.user, action="attendance.created", instance=record)
        messages.success(request, f"Attendance saved for {record.student.full_name}.")
        return redirect("attendance")
    return render(
        request,
        "school/form.html",
        {"form": form, "title": "Record attendance", "eyebrow": "Daily attendance", "cancel_url": "attendance"},
    )
