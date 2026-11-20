from decimal import Decimal

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q, Sum
from django.shortcuts import render
from django.utils import timezone

from ..access import accessible_students, is_school_admin, is_super_admin
from ..models import Attendance, Employee, FeePayment, Student, User
from ..view_helpers import PORTAL_ROLES, month_windows


@login_required
def dashboard(request):
    if request.user.role in PORTAL_ROLES:
        return my_portal(request)

    today = timezone.localdate()
    can_manage_students = is_school_admin(request.user)
    can_view_students = can_manage_students or request.user.role == User.Role.TEACHER
    can_view_staff = can_manage_students
    can_view_fees = can_manage_students or request.user.role == User.Role.ACCOUNTANT
    students = accessible_students(request.user)

    month_total = None
    chart_data = []
    recent_payments = []
    if can_view_fees:
        month_start = today.replace(day=1)
        month_total = FeePayment.objects.filter(payment_date__gte=month_start, payment_date__lte=today).aggregate(
            total=Sum("amount")
        )["total"] or Decimal("0.00")
        for start, end in month_windows(today):
            total = FeePayment.objects.filter(payment_date__gte=start, payment_date__lte=min(end, today)).aggregate(
                total=Sum("amount")
            )["total"] or Decimal("0.00")
            chart_data.append({"label": start.strftime("%b %Y"), "total": float(total)})
        recent_payments = FeePayment.objects.select_related("student")[:6]

    attendance_stats = {"total": 0, "present": 0, "absent": 0}
    if can_view_students:
        attendance_records = Attendance.objects.filter(date=today, student__in=students)
        attendance_stats = attendance_records.aggregate(
            total=Count("id"),
            present=Count("id", filter=Q(status__in=[Attendance.Status.PRESENT, Attendance.Status.LATE])),
            absent=Count("id", filter=Q(status=Attendance.Status.ABSENT)),
        )
    attendance_rate = (
        round(attendance_stats["present"] * 100 / attendance_stats["total"])
        if attendance_stats["total"]
        else 0
    )

    context = {
        "is_staff_workspace": request.user.role == User.Role.STAFF,
        "staff_profile": (
            Employee.objects.filter(user=request.user).select_related("department").first()
            if request.user.role == User.Role.STAFF
            else None
        ),
        "can_view_students": can_view_students,
        "can_view_staff": can_view_staff,
        "can_view_fees": can_view_fees,
        "can_manage_students": can_manage_students,
        "can_manage_digital_ids": is_super_admin(request.user),
        "active_students": students.filter(status=Student.Status.ENROLLED).count() if can_view_students else None,
        "active_staff": Employee.objects.filter(is_active=True).count() if can_view_staff else None,
        "total_teachers": User.objects.filter(role=User.Role.TEACHER, is_active=True).count() if can_view_staff else None,
        "month_total": month_total,
        "attendance_rate": attendance_rate,
        "attendance_count": attendance_stats["total"],
        "present_count": attendance_stats["present"],
        "absent_count": attendance_stats["absent"],
        "chart_data": chart_data,
        "recent_students": students.order_by("-created_at")[:6] if can_view_students else [],
        "recent_payments": recent_payments,
        "today": today,
    }
    return render(request, "school/dashboard.html", context)


@login_required
def my_portal(request):
    if request.user.role not in PORTAL_ROLES:
        raise PermissionDenied
    students = accessible_students(request.user).select_related("user")
    student_ids = students.values("pk")
    attendance_records = Attendance.objects.filter(student_id__in=student_ids).select_related("student")[:10]
    payments = FeePayment.objects.filter(student_id__in=student_ids).select_related("student")[:10]
    return render(
        request,
        "school/portal_dashboard.html",
        {
            "students": students,
            "is_parent": request.user.role == User.Role.PARENT,
            "attendance_records": attendance_records,
            "payments": payments,
            "attendance_count": Attendance.objects.filter(student_id__in=student_ids).count(),
            "fee_total": FeePayment.objects.filter(student_id__in=student_ids).aggregate(total=Sum("amount"))["total"]
            or Decimal("0.00"),
        },
    )
