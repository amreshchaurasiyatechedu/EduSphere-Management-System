from datetime import date
from decimal import Decimal
import re

from django.core.exceptions import ValidationError
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.academics.models import AcademicSession, ClassRoom, Enrollment, Section
from apps.communication.models import Notice
from apps.finance.models import FeeCategory, FeeStructure, StudentFee
from apps.operations.models import ActivityLog, LeaveApplication
from school.models import Employee, FeePayment, Student, Teacher, User


class BackendCrudTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_user(
            username="backend-admin",
            password="Backend-Test-Password-987!",
            role=User.Role.SCHOOL_ADMIN,
        )
        self.teacher = User.objects.create_user(
            username="backend-teacher",
            password="Backend-Test-Password-987!",
            role=User.Role.TEACHER,
        )

    def test_academic_crud_is_role_protected_and_saves_database_records(self):
        self.client.force_login(self.teacher)
        response = self.client.get(reverse("academics:session_list"))
        self.assertEqual(response.status_code, 403)

        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("academics:session_create"),
            {
                "name": "Backend 2026-27",
                "start_date": "2026-04-01",
                "end_date": "2027-03-31",
                "is_current": "on",
            },
        )
        self.assertRedirects(response, reverse("academics:session_list"))
        session = AcademicSession.objects.get(name="Backend 2026-27")
        self.assertTrue(session.is_current)

        response = self.client.post(
            reverse("academics:session_edit", args=[session.pk]),
            {
                "name": "Backend 2026-27 Updated",
                "start_date": "2026-04-01",
                "end_date": "2027-03-31",
                "is_current": "",
            },
        )
        self.assertRedirects(response, reverse("academics:session_list"))
        session.refresh_from_db()
        self.assertFalse(session.is_current)
        self.assertEqual(session.name, "Backend 2026-27 Updated")

    def test_academic_rejects_invalid_session_dates_in_transaction(self):
        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("academics:session_create"),
            {
                "name": "Invalid Session",
                "start_date": "2027-04-01",
                "end_date": "2027-03-31",
                "is_current": "",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertFalse(AcademicSession.objects.filter(name="Invalid Session").exists())

    def test_fee_structure_and_student_assignment_crud(self):
        session = AcademicSession.objects.create(
            name="Fee 2026-27",
            start_date=date(2026, 4, 1),
            end_date=date(2027, 3, 31),
        )
        classroom = ClassRoom.objects.create(session=session, name="Grade 9")
        section = Section.objects.create(classroom=classroom, name="A")
        student = Student.objects.create(
            admission_number="BE-100",
            first_name="Backend",
            last_name="Student",
            grade="Grade 9",
            guardian_name="Guardian",
            guardian_phone="1234567890",
        )
        Enrollment.objects.create(student=student, section=section)

        self.client.force_login(self.admin)
        category_response = self.client.post(
            reverse("finance:category_create"),
            {"name": "Library", "code": "LIBRARY", "description": "", "is_active": "on"},
        )
        self.assertRedirects(category_response, reverse("finance:category_list"))

        category = FeeCategory.objects.get(code="LIBRARY")
        structure_response = self.client.post(
            reverse("finance:structure_create"),
            {
                "session": session.pk,
                "classroom": classroom.pk,
                "category": category.pk,
                "amount": "1250.00",
                "due_date": "2026-05-01",
                "description": "",
            },
        )
        self.assertRedirects(structure_response, reverse("finance:structure_list"))

        structure = FeeStructure.objects.get(category=category)
        assignment_response = self.client.post(
            reverse("finance:student_fee_create"),
            {
                "student": student.pk,
                "fee_structure": structure.pk,
                "amount_due": "",
                "due_date": "2026-05-01",
            },
        )
        self.assertRedirects(assignment_response, reverse("finance:student_fee_list"))
        assignment = StudentFee.objects.get(student=student, fee_structure=structure)
        self.assertEqual(assignment.balance_due, Decimal("1250.00"))

    def test_assigned_fee_payment_uses_transactional_service_and_enforces_balance(self):
        session = AcademicSession.objects.create(
            name="Payment 2026-27",
            start_date=date(2026, 4, 1),
            end_date=date(2027, 3, 31),
        )
        classroom = ClassRoom.objects.create(session=session, name="Grade 10")
        section = Section.objects.create(classroom=classroom, name="A")
        student = Student.objects.create(
            admission_number="BE-101",
            first_name="Payment",
            last_name="Student",
            grade="Grade 10",
            guardian_name="Guardian",
            guardian_phone="1234567890",
        )
        Enrollment.objects.create(student=student, section=section)
        category = FeeCategory.objects.create(name="Tuition", code="BE-TUITION")
        structure = FeeStructure.objects.create(
            session=session,
            classroom=classroom,
            category=category,
            amount=Decimal("1000.00"),
            due_date=date(2026, 5, 1),
        )
        assignment = StudentFee.objects.create(student=student, fee_structure=structure)

        self.client.force_login(self.admin)
        response = self.client.post(
            reverse("fee_create"),
            {
                "student": student.pk,
                "student_fee": assignment.pk,
                "fee_type": "Tuition",
                "amount": "400.00",
                "payment_date": timezone.localdate().isoformat(),
                "method": "cash",
                "note": "Backend CRUD test",
            },
        )
        self.assertRedirects(response, reverse("fees"))
        payment = FeePayment.objects.get(student_fee=assignment)
        self.assertEqual(payment.amount, Decimal("400.00"))
        assignment.refresh_from_db()
        self.assertEqual(assignment.balance_due, Decimal("600.00"))

        response = self.client.post(
            reverse("fee_create"),
            {
                "student": student.pk,
                "student_fee": assignment.pk,
                "fee_type": "Tuition",
                "amount": "601.00",
                "payment_date": timezone.localdate().isoformat(),
                "method": "cash",
                "note": "Overpayment",
            },
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(FeePayment.objects.filter(student_fee=assignment).count(), 1)

    def test_notice_and_leave_crud_uses_validated_models(self):
        employee = Employee.objects.create(
            employee_id="BE-STAFF-1",
            first_name="Backend",
            last_name="Employee",
            designation="Administrator",
        )
        self.client.force_login(self.admin)

        notice_response = self.client.post(
            reverse("communication:notice_create"),
            {
                "title": "Backend notice",
                "body": "This notice was created by the application CRUD.",
                "target_role": "",
                "section": "",
                "publish_at": timezone.now().strftime("%Y-%m-%dT%H:%M"),
                "expires_at": "",
                "is_published": "on",
            },
        )
        self.assertRedirects(notice_response, reverse("communication:notice_list"))
        self.assertTrue(Notice.objects.filter(title="Backend notice", is_published=True).exists())

        leave_response = self.client.post(
            reverse("operations:leave_create"),
            {
                "staff": employee.pk,
                "start_date": "2026-11-20",
                "end_date": "2026-11-22",
                "reason": "Professional development",
                "status": "pending",
            },
        )
        self.assertRedirects(leave_response, reverse("operations:leave_list"))
        leave = LeaveApplication.objects.get(staff=employee)
        self.assertEqual(leave.status, LeaveApplication.Status.PENDING)

        invalid_leave = LeaveApplication(
            staff=employee,
            start_date=date(2026, 11, 22),
            end_date=date(2026, 11, 20),
            reason="Invalid",
        )
        with self.assertRaises(ValidationError):
            invalid_leave.full_clean()

    def test_new_management_routes_reject_student_parent_and_accountant_roles(self):
        unauthorized_users = [
            (User.objects.create_user(username="security-student", role=User.Role.STUDENT), [
                reverse("academics:session_list"),
                reverse("finance:category_list"),
                reverse("communication:notice_list"),
                reverse("operations:leave_list"),
            ]),
            (User.objects.create_user(username="security-parent", role=User.Role.PARENT), [
                reverse("academics:session_list"),
                reverse("finance:category_list"),
                reverse("communication:notice_list"),
                reverse("operations:leave_list"),
            ]),
            (self.teacher, [
                reverse("academics:session_list"),
                reverse("finance:category_list"),
                reverse("communication:notice_list"),
                reverse("operations:leave_list"),
            ]),
            (User.objects.create_user(username="security-accountant", role=User.Role.ACCOUNTANT), [
                reverse("academics:session_list"),
                reverse("communication:notice_list"),
                reverse("operations:leave_list"),
            ]),
        ]

        for user, protected_urls in unauthorized_users:
            self.client.force_login(user)
            for url in protected_urls:
                with self.subTest(user=user.username, url=url):
                    response = self.client.get(url)
                    self.assertEqual(response.status_code, 403)

    def test_central_account_create_links_profiles_and_enforces_uniqueness(self):
        student = Student.objects.create(
            admission_number="ACCOUNT-STUDENT",
            first_name="Account",
            last_name="Student",
            grade="Grade 10",
            guardian_name="Guardian",
            guardian_phone="1234567890",
        )
        employee = Employee.objects.create(
            employee_id="ACCOUNT-STAFF",
            first_name="Account",
            last_name="Staff",
            designation="Clerk",
        )
        teacher_employee = Employee.objects.create(
            employee_id="ACCOUNT-TEACHER",
            first_name="Account",
            last_name="Teacher",
            designation="Teacher",
        )
        teacher_profile = Teacher.objects.create(staff=teacher_employee)

        self.client.force_login(self.admin)
        student_response = self.client.post(
            reverse("account_create"),
            {
                "profile_type": "student",
                "student_profile": student.pk,
                "teacher_profile": "",
                "staff_profile": "",
                "username": "account.student",
                "email": "student.account@example.test",
                "first_name": "Account",
                "last_name": "Student",
                "role": User.Role.STUDENT,
                "is_active": "on",
                "temporary_password": "Initial-Student-Password-987!",
            },
        )
        self.assertRedirects(student_response, reverse("account_list"))
        student_account = User.objects.get(username="account.student")
        student.refresh_from_db()
        self.assertEqual(student.user, student_account)
        self.assertTrue(student_account.must_change_password)
        self.assertNotIn("Temporary password:", student_response.content.decode())
        self.assertEqual(mail.outbox[-1].to, ["student.account@example.test"])
        temporary_password = re.search(
            r"Temporary password: (\S+)", mail.outbox[-1].body
        ).group(1)
        self.assertTrue(student_account.check_password(temporary_password))

        staff_response = self.client.post(
            reverse("account_create"),
            {
                "profile_type": "staff",
                "student_profile": "",
                "teacher_profile": "",
                "staff_profile": employee.pk,
                "username": "account.staff",
                "email": "staff.account@example.test",
                "first_name": "Account",
                "last_name": "Staff",
                "role": User.Role.STAFF,
                "is_active": "on",
                "temporary_password": "Initial-Staff-Password-987!",
            },
        )
        self.assertRedirects(staff_response, reverse("account_list"))
        employee.refresh_from_db()
        staff_account = User.objects.get(username="account.staff")
        self.assertEqual(employee.user, staff_account)

        teacher_response = self.client.post(
            reverse("account_create"),
            {
                "profile_type": "teacher",
                "student_profile": "",
                "teacher_profile": teacher_profile.pk,
                "staff_profile": "",
                "username": "account.teacher",
                "email": "teacher.account@example.test",
                "first_name": "Account",
                "last_name": "Teacher",
                "role": User.Role.TEACHER,
                "is_active": "on",
            },
        )
        self.assertRedirects(teacher_response, reverse("account_list"))
        teacher_employee.refresh_from_db()
        teacher_account = User.objects.get(username="account.teacher")
        self.assertEqual(teacher_employee.user, teacher_account)
        self.assertTrue(teacher_account.must_change_password)
        self.assertEqual(mail.outbox[-1].to, ["teacher.account@example.test"])

        duplicate_response = self.client.post(
            reverse("account_create"),
            {
                "profile_type": "student",
                "student_profile": "",
                "teacher_profile": "",
                "staff_profile": "",
                "username": "ACCOUNT.STUDENT",
                "email": "student.account@example.test",
                "first_name": "Duplicate",
                "last_name": "Account",
                "role": User.Role.STUDENT,
                "is_active": "on",
                "temporary_password": "Initial-Duplicate-Password-987!",
            },
        )
        self.assertEqual(duplicate_response.status_code, 200)
        self.assertContains(duplicate_response, "already")

    def test_central_account_edit_activation_and_role_are_authorized(self):
        account = User.objects.create_user(
            username="account-edit",
            email="account.edit@example.test",
            role=User.Role.STAFF,
        )
        self.client.force_login(self.admin)

        response = self.client.post(
            reverse("account_edit", kwargs={"pk": account.pk}),
            {
                "username": "account.edit.updated",
                "email": "account.edit.updated@example.test",
                "first_name": "Updated",
                "last_name": "Account",
                "role": User.Role.STAFF,
                "is_active": "",
            },
        )
        self.assertRedirects(response, reverse("account_list"))
        account.refresh_from_db()
        self.assertFalse(account.is_active)
        self.assertEqual(account.username, "account.edit.updated")

        unauthorized = User.objects.create_user(
            username="unauthorized-account-manager",
            role=User.Role.STAFF,
        )
        self.client.force_login(unauthorized)
        self.assertEqual(
            self.client.get(reverse("account_list")).status_code,
            403,
        )

    def test_administrator_password_reset_revokes_old_password_and_sends_link(self):
        account = User.objects.create_user(
            username="account-reset",
            email="account.reset@example.test",
            password="Original-Account-Password-987!",
            role=User.Role.STAFF,
        )
        self.client.force_login(self.admin)

        response = self.client.post(
            reverse("account_reset_credentials", args=[account.pk])
        )

        self.assertRedirects(response, reverse("account_list"))
        account.refresh_from_db()
        self.assertFalse(account.check_password("Original-Account-Password-987!"))
        self.assertTrue(account.must_change_password)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("password/reset/", mail.outbox[0].body)
        self.assertNotIn("Temporary password:", response.content.decode())
        self.assertTrue(
            ActivityLog.objects.filter(
                action="account.credentials_reset_requested",
                object_id=str(account.pk),
            ).exists()
        )

        self.assertEqual(
            self.client.get(reverse("account_reset_credentials", args=[account.pk])).status_code,
            405,
        )
