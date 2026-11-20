from datetime import date

from django.core.exceptions import ValidationError
from django.test import TestCase

from school.models import Employee

from .models import ActivityLog, LeaveApplication


class OperationsModelTests(TestCase):
    def test_leave_dates_cannot_be_reversed(self):
        staff = Employee.objects.create(
            employee_id="STAFF-200",
            first_name="Asha",
            last_name="Khan",
            designation="Librarian",
        )
        leave = LeaveApplication(
            staff=staff,
            start_date=date(2026, 8, 20),
            end_date=date(2026, 8, 19),
            reason="Personal leave",
        )

        with self.assertRaises(ValidationError):
            leave.full_clean()

    def test_activity_log_stores_structured_metadata(self):
        log_entry = ActivityLog.objects.create(
            action="student.updated",
            object_type="school.Student",
            object_id="42",
            metadata={"changed_fields": ["grade"]},
        )

        self.assertEqual(log_entry.metadata["changed_fields"], ["grade"])
