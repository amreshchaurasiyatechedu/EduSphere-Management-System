from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings

from apps.academics.models import ExamSchedule, Result, Timetable
from apps.communication.models import Event, Notice
from apps.finance.models import StudentFee
from school.models import Attendance, FeePayment, Parent, ParentStudent, Student, Teacher, User


class GenerateSampleDataCommandTests(TestCase):
    password = "Local-Demo-Password-987!"

    @override_settings(DEBUG=True)
    def test_command_creates_linked_data_and_is_idempotent(self):
        call_command("generate_sample_data", password=self.password, verbosity=0)

        self.assertEqual(User.objects.count(), 37)
        self.assertTrue(User.objects.get(username="demo.superadmin").is_superuser)
        self.assertTrue(User.objects.get(username="demo.admin").check_password(self.password))
        self.assertEqual(Teacher.objects.count(), 5)
        self.assertEqual(Student.objects.count(), 20)
        self.assertEqual(Parent.objects.count(), 10)
        self.assertEqual(ParentStudent.objects.count(), 20)
        self.assertEqual(Attendance.objects.count(), 200)
        self.assertEqual(StudentFee.objects.count(), 60)
        self.assertGreater(FeePayment.objects.count(), 0)
        self.assertEqual(ExamSchedule.objects.count(), 20)
        self.assertEqual(Result.objects.count(), 100)
        self.assertEqual(Timetable.objects.count(), 20)
        self.assertEqual(Notice.objects.count(), 2)
        self.assertEqual(Event.objects.count(), 1)

        school_admin = User.objects.get(username="demo.admin")
        school_admin.set_password("Changed-After-Generation-987!")
        school_admin.save(update_fields=["password"])

        call_command("generate_sample_data", password=self.password, verbosity=0)

        self.assertEqual(User.objects.count(), 37)
        self.assertEqual(Student.objects.count(), 20)
        self.assertEqual(Attendance.objects.count(), 200)
        self.assertEqual(StudentFee.objects.count(), 60)
        self.assertEqual(ExamSchedule.objects.count(), 20)
        self.assertEqual(Result.objects.count(), 100)
        self.assertEqual(Timetable.objects.count(), 20)
        self.assertEqual(Notice.objects.count(), 2)
        self.assertEqual(Event.objects.count(), 1)
        self.assertTrue(User.objects.get(username="demo.admin").check_password("Changed-After-Generation-987!"))

    @override_settings(DEBUG=False)
    def test_command_refuses_to_run_outside_local_debug_settings(self):
        with self.assertRaisesMessage(CommandError, "only be generated when DEBUG=True"):
            call_command("generate_sample_data", password=self.password, verbosity=0)

        self.assertFalse(User.objects.filter(username__startswith="demo.").exists())
