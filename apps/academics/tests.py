from datetime import date, datetime, time
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.utils import timezone

from school.models import Department, Employee, Teacher, User

from .models import (
    AcademicSession,
    ClassRoom,
    Enrollment,
    ExamSchedule,
    Examination,
    Result,
    Room,
    Section,
    Subject,
    SubjectAssignment,
    Timetable,
)
from .services import save_timetable_entry
from school.access import accessible_students


class AcademicModelTests(TestCase):
    def setUp(self):
        self.session = AcademicSession.objects.create(
            name="2026-27",
            start_date=date(2026, 4, 1),
            end_date=date(2027, 3, 31),
            is_current=True,
        )
        self.classroom = ClassRoom.objects.create(session=self.session, name="Grade 8")
        self.section = Section.objects.create(classroom=self.classroom, name="A")
        department = Department.objects.create(name="Science")
        teacher_user = User.objects.create_user(username="science-teacher", role=User.Role.TEACHER)
        staff = Employee.objects.create(
            employee_id="T-100",
            first_name="Mira",
            last_name="Rao",
            designation="Teacher",
            department=department,
            user=teacher_user,
        )
        self.teacher = Teacher.objects.create(staff=staff)
        self.subject = Subject.objects.create(code="SCI-8", name="Science")
        self.room = Room.objects.create(name="R-101")

    def test_only_one_academic_session_can_be_current(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                AcademicSession.objects.create(
                    name="2027-28",
                    start_date=date(2027, 4, 1),
                    end_date=date(2028, 3, 31),
                    is_current=True,
                )

    def test_enrollment_prevents_two_active_sections_in_one_session(self):
        student = self._student("S-100")
        Enrollment.objects.create(student=student, section=self.section)
        another_section = Section.objects.create(classroom=self.classroom, name="B")
        enrollment = Enrollment(student=student, section=another_section)

        with self.assertRaises(ValidationError):
            enrollment.full_clean()

    def test_timetable_service_rejects_teacher_and_room_overlaps(self):
        SubjectAssignment.objects.create(teacher=self.teacher, section=self.section, subject=self.subject)
        first = Timetable(
            section=self.section,
            subject=self.subject,
            teacher=self.teacher,
            room=self.room,
            weekday=Timetable.Weekday.MONDAY,
            starts_at=time(9, 0),
            ends_at=time(10, 0),
        )
        save_timetable_entry(first)
        second_section = Section.objects.create(classroom=self.classroom, name="B")
        overlapping = Timetable(
            section=second_section,
            subject=self.subject,
            teacher=self.teacher,
            room=Room.objects.create(name="R-102"),
            weekday=Timetable.Weekday.MONDAY,
            starts_at=time(9, 30),
            ends_at=time(10, 30),
        )

        with self.assertRaises(ValidationError):
            save_timetable_entry(overlapping)

    def test_result_rejects_marks_above_scheduled_maximum(self):
        student = self._student("S-101")
        Enrollment.objects.create(student=student, section=self.section)
        examination = Examination.objects.create(
            session=self.session,
            name="Midterm",
            starts_on=date(2026, 9, 1),
            ends_on=date(2026, 9, 10),
        )
        schedule = ExamSchedule.objects.create(
            examination=examination,
            section=self.section,
            subject=self.subject,
            scheduled_at=timezone.make_aware(datetime(2026, 9, 2, 9, 0)),
            duration_minutes=60,
            maximum_marks=Decimal("80.00"),
        )
        result = Result(exam_schedule=schedule, student=student, marks_obtained=Decimal("80.01"))

        with self.assertRaises(ValidationError):
            result.full_clean()

    def test_academic_teacher_assignments_scope_students(self):
        student = self._student("S-102")
        Enrollment.objects.create(student=student, section=self.section)
        self.assertFalse(accessible_students(self.teacher.staff.user).filter(pk=student.pk).exists())

        SubjectAssignment.objects.create(teacher=self.teacher, section=self.section, subject=self.subject)
        self.assertTrue(accessible_students(self.teacher.staff.user).filter(pk=student.pk).exists())

    def _student(self, admission_number):
        from school.models import Student

        return Student.objects.create(
            admission_number=admission_number,
            first_name="Student",
            last_name="Test",
            grade="Grade 8",
            guardian_name="Guardian",
            guardian_phone="1234567890",
        )
