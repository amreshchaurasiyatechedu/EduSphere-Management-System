from io import BytesIO
import os
import tempfile
from datetime import date
from decimal import Decimal
from pathlib import Path

from django.core import mail
from django.db import IntegrityError, transaction
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.operations.models import ActivityLog
from .forms import AttendanceForm, FeePaymentForm, StudentForm
from .models import Attendance, Department, Employee, FeePayment, Parent, ParentStudent, Student, Teacher, TeacherGroupAssignment, User


class EduSphereWorkflowTests(TestCase):
    def setUp(self):
        self.teacher = User.objects.create_user(
            username="teacher",
            password="test-password-not-used-in-production",
            role=User.Role.TEACHER,
        )
        self.student = Student.objects.create(
            admission_number="ES-1001",
            first_name="Aarav",
            last_name="Shah",
            grade="Grade 8",
            guardian_name="Mira Shah",
            guardian_phone="9876543210",
        )

    def test_teacher_can_view_students_but_not_fee_ledger(self):
        self.client.force_login(self.teacher)

        self.assertEqual(self.client.get(reverse("students")).status_code, 200)
        self.assertEqual(self.client.get(reverse("teachers")).status_code, 403)
        self.assertEqual(self.client.get(reverse("fees")).status_code, 403)

    def test_teacher_dashboard_does_not_expose_finance_totals(self):
        self.client.force_login(self.teacher)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Collected this month")
        self.assertNotContains(response, "Recent fee payments")

    def test_accountant_dashboard_does_not_link_to_restricted_student_register(self):
        accountant = User.objects.create_user(
            username="accounts-dashboard",
            password="test-password-not-used-in-production",
            role=User.Role.ACCOUNTANT,
        )
        self.client.force_login(accountant)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, "Recently added students")

    def test_dashboard_chart_uses_recorded_fee_totals(self):
        accountant = User.objects.create_user(
            username="accounts-chart",
            password="test-password-not-used-in-production",
            role=User.Role.ACCOUNTANT,
        )
        self.student.fee_payments.create(
            fee_type="Tuition fee",
            amount=Decimal("4321.00"),
            payment_date=timezone.localdate(),
        )
        self.client.force_login(accountant)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'id="fee-collection-chart"')
        self.assertEqual(response.context["chart_data"][-1]["total"], 4321.0)

    def test_attendance_form_rejects_second_record_for_same_student_and_date(self):
        Attendance.objects.create(student=self.student, date=date(2026, 11, 20), status=Attendance.Status.PRESENT)

        form = AttendanceForm(
            data={
                "student": self.student.pk,
                "date": "2026-11-20",
                "status": Attendance.Status.ABSENT,
                "note": "",
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn("__all__", form.errors)

    def test_fee_form_rejects_non_positive_payment(self):
        form = FeePaymentForm(
            data={
                "student": self.student.pk,
                "fee_type": "Tuition fee",
                "amount": "0.00",
                "payment_date": "2026-11-20",
                "method": "cash",
                "note": "",
            }
        )

        self.assertFalse(form.is_valid())
        self.assertIn("amount", form.errors)

    def test_payment_receipt_is_generated_and_payment_is_recorded(self):
        self.client.force_login(
            User.objects.create_user(
                username="accounts",
                password="test-password-not-used-in-production",
                role=User.Role.ACCOUNTANT,
            )
        )

        response = self.client.post(
            reverse("fee_create"),
            {
                "student": self.student.pk,
                "fee_type": "Tuition fee",
                "amount": "12500.00",
                "payment_date": "2026-11-20",
                "method": "bank_transfer",
                "note": "",
            },
        )

        self.assertRedirects(response, reverse("fees"))
        payment = self.student.fee_payments.get()
        self.assertEqual(payment.amount, Decimal("12500.00"))
        self.assertTrue(payment.receipt_number.startswith("ES-"))
        self.assertTrue(ActivityLog.objects.filter(action="fee_payment.created").exists())

    def test_attendance_creation_persists_and_duplicate_is_rejected(self):
        administrator = User.objects.create_user(
            username="attendance-admin",
            password="test-password-not-used-in-production",
            role=User.Role.SCHOOL_ADMIN,
        )
        self.client.force_login(administrator)
        attendance_data = {
            "student": self.student.pk,
            "date": timezone.localdate().isoformat(),
            "status": Attendance.Status.PRESENT,
            "note": "",
        }

        response = self.client.post(reverse("attendance_create"), attendance_data)
        self.assertRedirects(response, reverse("attendance"))
        self.assertEqual(Attendance.objects.filter(student=self.student).count(), 1)
        self.assertTrue(ActivityLog.objects.filter(action="attendance.created").exists())

        response = self.client.post(reverse("attendance_create"), attendance_data)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Attendance.objects.filter(student=self.student).count(), 1)


    def test_accountant_can_export_database_fee_payments_as_pdf(self):
        payment = self.student.fee_payments.create(
            fee_type="Tuition fee",
            amount=Decimal("12500.00"),
            payment_date=date(2026, 11, 20),
        )
        accountant = User.objects.create_user(
            username="accounts-export",
            password="test-password-not-used-in-production",
            role=User.Role.ACCOUNTANT,
        )
        self.client.force_login(accountant)

        response = self.client.get(reverse("fee_report_pdf"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "application/pdf")
        self.assertIn(b"%PDF", response.content)
        self.assertIn(payment.receipt_number.encode(), response.content)

    def test_administrator_can_add_and_update_student_profile(self):
        administrator = User.objects.create_user(
            username="admin",
            password="test-password-not-used-in-production",
            role=User.Role.SCHOOL_ADMIN,
        )
        self.client.force_login(administrator)
        student_data = {
            "admission_number": "ES-2001",
            "first_name": "Leela",
            "last_name": "Rao",
            "email": "",
            "date_of_birth": "",
            "grade": "Grade 6",
            "section": "A",
            "guardian_name": "Arun Rao",
            "guardian_phone": "9876543210",
            "photo": "",
            "status": "enrolled",
            "admitted_on": "2026-04-01",
        }

        response = self.client.post(reverse("student_create"), student_data)
        student = Student.objects.get(admission_number="ES-2001")
        self.assertRedirects(response, reverse("student_detail", kwargs={"pk": student.pk}))

        student_data["grade"] = "Grade 7"
        response = self.client.post(reverse("student_edit", kwargs={"pk": student.pk}), student_data)

        self.assertRedirects(response, reverse("student_detail", kwargs={"pk": student.pk}))
        student.refresh_from_db()
        self.assertEqual(student.grade, "Grade 7")

    def test_administrator_can_upload_student_photo(self):
        administrator = User.objects.create_user(
            username="admin-photo",
            password="test-password-not-used-in-production",
            role=User.Role.SCHOOL_ADMIN,
        )
        self.client.force_login(administrator)
        image_buffer = BytesIO()
        Image.new("RGB", (2, 2), color=(107, 74, 46)).save(image_buffer, format="PNG")
        image = SimpleUploadedFile(
            "student.png",
            image_buffer.getvalue(),
            content_type="image/png",
        )

        with tempfile.TemporaryDirectory() as media_root:
            with self.settings(MEDIA_ROOT=media_root):
                response = self.client.post(
                    reverse("student_edit", kwargs={"pk": self.student.pk}),
                    {
                        "admission_number": self.student.admission_number,
                        "first_name": self.student.first_name,
                        "last_name": self.student.last_name,
                        "email": "",
                        "date_of_birth": "",
                        "grade": self.student.grade,
                        "section": "",
                        "guardian_name": self.student.guardian_name,
                        "guardian_phone": self.student.guardian_phone,
                        "status": self.student.status,
                        "admitted_on": "2026-04-01",
                        "photo": image,
                    },
                )

                self.assertRedirects(response, reverse("student_detail", kwargs={"pk": self.student.pk}))
                self.student.refresh_from_db()
                self.assertRegex(self.student.photo.name, r"^students/[a-f0-9]{32}\.png$")
                self.assertTrue(Path(media_root, self.student.photo.name).is_file())

                photo_response = self.client.get(reverse("student_photo", kwargs={"pk": self.student.pk}))
                self.assertEqual(photo_response.status_code, 200)
                self.assertEqual(photo_response["Content-Type"], "image/png")
                self.assertEqual(photo_response["Cache-Control"], "private, no-store")
                try:
                    self.assertTrue(b"".join(photo_response.streaming_content))
                finally:
                    photo_response.close()

                student_user = User.objects.create_user(
                    username="photo-owner",
                    password="test-password-not-used-in-production",
                    role=User.Role.STUDENT,
                )
                self.student.user = student_user
                self.student.save()
                self.client.force_login(student_user)
                owner_photo_response = self.client.get(reverse("student_photo", kwargs={"pk": self.student.pk}))
                self.assertEqual(owner_photo_response.status_code, 200)
                try:
                    self.assertTrue(b"".join(owner_photo_response.streaming_content))
                finally:
                    owner_photo_response.close()

                accountant = User.objects.create_user(
                    username="photo-accountant",
                    password="test-password-not-used-in-production",
                    role=User.Role.ACCOUNTANT,
                )
                self.client.force_login(accountant)
                self.assertEqual(
                    self.client.get(reverse("student_photo", kwargs={"pk": self.student.pk})).status_code,
                    403,
                )

    def test_student_photo_rejects_spoofed_content_and_oversized_uploads(self):
        mismatched_buffer = BytesIO()
        Image.new("RGB", (2, 2), color=(107, 74, 46)).save(mismatched_buffer, format="PNG")
        mismatched_extension = SimpleUploadedFile(
            "image.jpg",
            mismatched_buffer.getvalue(),
            content_type="image/jpeg",
        )
        form = StudentForm(
            data={
                "admission_number": "ES-4000",
                "first_name": "Wrong",
                "last_name": "Extension",
                "grade": "Grade 1",
                "section": "",
                "guardian_name": "Guardian",
                "guardian_phone": "1234567890",
                "status": "enrolled",
                "admitted_on": "2026-04-01",
            },
            files={"photo": mismatched_extension},
        )
        self.assertFalse(form.is_valid())
        self.assertIn("extension does not match", str(form.errors["photo"]))

        spoofed_image = SimpleUploadedFile("not-really.jpg", b"not an image", content_type="image/jpeg")
        form = StudentForm(
            data={
                "admission_number": "ES-4001",
                "first_name": "Test",
                "last_name": "Image",
                "grade": "Grade 1",
                "section": "",
                "guardian_name": "Guardian",
                "guardian_phone": "1234567890",
                "status": "enrolled",
                "admitted_on": "2026-04-01",
            },
            files={"photo": spoofed_image},
        )
        self.assertFalse(form.is_valid())
        self.assertIn("photo", form.errors)

        image_buffer = BytesIO()
        Image.frombytes("RGB", (1500, 1500), os.urandom(1500 * 1500 * 3)).save(image_buffer, format="PNG")
        oversized_image = SimpleUploadedFile("large.png", image_buffer.getvalue(), content_type="image/png")
        form = StudentForm(
            data={
                "admission_number": "ES-4002",
                "first_name": "Large",
                "last_name": "Image",
                "grade": "Grade 1",
                "section": "",
                "guardian_name": "Guardian",
                "guardian_phone": "1234567890",
                "status": "enrolled",
                "admitted_on": "2026-04-01",
            },
            files={"photo": oversized_image},
        )
        self.assertFalse(form.is_valid())
        self.assertIn("photo", form.errors)
        self.assertIn("smaller than 5 MB", str(form.errors["photo"]))

    def test_student_delete_requires_post_and_records_audit(self):
        administrator = User.objects.create_user(
            username="student-delete-admin",
            password="test-password-not-used-in-production",
            role=User.Role.SCHOOL_ADMIN,
        )
        self.client.force_login(administrator)

        confirmation = self.client.get(reverse("student_delete", kwargs={"pk": self.student.pk}))
        self.assertEqual(confirmation.status_code, 200)
        response = self.client.post(reverse("student_delete", kwargs={"pk": self.student.pk}))

        self.assertRedirects(response, reverse("students"))
        self.assertFalse(Student.objects.filter(pk=self.student.pk).exists())
        self.assertTrue(
            ActivityLog.objects.filter(actor=administrator, action="student.deleted", object_id=str(self.student.pk)).exists()
        )

    def test_student_delete_requires_csrf_token(self):
        administrator = User.objects.create_user(
            username="csrf-admin",
            password="test-password-not-used-in-production",
            role=User.Role.SCHOOL_ADMIN,
        )
        client = Client(enforce_csrf_checks=True)
        client.force_login(administrator)

        response = client.post(reverse("student_delete", kwargs={"pk": self.student.pk}))

        self.assertEqual(response.status_code, 403)
        self.assertTrue(Student.objects.filter(pk=self.student.pk).exists())

    def test_student_with_payment_cannot_be_deleted(self):
        administrator = User.objects.create_user(
            username="protected-delete-admin",
            password="test-password-not-used-in-production",
            role=User.Role.SCHOOL_ADMIN,
        )
        FeePayment.objects.create(
            student=self.student,
            fee_type="Tuition",
            amount=Decimal("100.00"),
            payment_date=timezone.localdate(),
        )
        self.client.force_login(administrator)

        response = self.client.post(reverse("student_delete", kwargs={"pk": self.student.pk}))

        self.assertRedirects(response, reverse("student_detail", kwargs={"pk": self.student.pk}))
        self.assertTrue(Student.objects.filter(pk=self.student.pk).exists())
        self.assertFalse(ActivityLog.objects.filter(action="student.deleted").exists())

    def test_teacher_profile_crud_is_role_protected_and_audited(self):
        administrator = User.objects.create_user(
            username="teacher-crud-admin",
            password="test-password-not-used-in-production",
            role=User.Role.SCHOOL_ADMIN,
        )
        teacher_user = User.objects.create_user(
            username="teacher-crud-account",
            password="test-password-not-used-in-production",
            role=User.Role.TEACHER,
        )
        staff = Employee.objects.create(
            employee_id="T-CRUD",
            first_name="Tara",
            last_name="Das",
            designation="Teacher",
            user=teacher_user,
        )
        unassigned_staff = Employee.objects.create(
            employee_id="T-UNASSIGNED",
            first_name="Una",
            last_name="Assigned",
            designation="Support staff",
        )
        self.client.force_login(administrator)

        invalid_response = self.client.post(
            reverse("teacher_create"),
            {"staff": unassigned_staff.pk, "qualification": "B.Ed", "specialization": "Mathematics"},
        )
        self.assertEqual(invalid_response.status_code, 200)
        self.assertFalse(Teacher.objects.filter(staff=unassigned_staff).exists())

        response = self.client.post(
            reverse("teacher_create"),
            {"staff": staff.pk, "qualification": "B.Ed", "specialization": "Mathematics"},
        )
        teacher = Teacher.objects.get(staff=staff)
        self.assertRedirects(response, reverse("teachers"))
        self.assertContains(self.client.get(reverse("teachers")), "Mathematics")

        response = self.client.post(
            reverse("teacher_edit", kwargs={"pk": teacher.pk}),
            {"staff": staff.pk, "qualification": "M.Ed", "specialization": "Science"},
        )
        self.assertRedirects(response, reverse("teachers"))
        teacher.refresh_from_db()
        self.assertEqual(teacher.qualification, "M.Ed")

        response = self.client.post(reverse("teacher_delete", kwargs={"pk": teacher.pk}))
        self.assertRedirects(response, reverse("teachers"))
        self.assertFalse(Teacher.objects.filter(pk=teacher.pk).exists())
        self.assertEqual(
            ActivityLog.objects.filter(
                actor=administrator,
                action__in=["teacher.created", "teacher.updated", "teacher.deleted"],
            ).count(),
            3,
        )

    def test_staff_crud_saves_normalized_department(self):
        administrator = User.objects.create_user(
            username="staff-crud-admin",
            password="test-password-not-used-in-production",
            role=User.Role.SCHOOL_ADMIN,
        )
        department = Department.objects.create(name="Library Services")
        self.client.force_login(administrator)
        staff_data = {
            "employee_id": "S-CRUD",
            "first_name": "Nina",
            "last_name": "Patel",
            "email": "",
            "phone": "",
            "designation": "Librarian",
            "department": department.pk,
            "date_joined": "2026-04-01",
            "is_active": "on",
        }

        response = self.client.post(reverse("staff_create"), staff_data)
        staff = Employee.objects.get(employee_id="S-CRUD")
        self.assertRedirects(response, reverse("staff"))
        self.assertEqual(staff.department, department)

        staff_data["designation"] = "Senior Librarian"
        response = self.client.post(reverse("staff_edit", kwargs={"pk": staff.pk}), staff_data)
        self.assertRedirects(response, reverse("staff"))
        staff.refresh_from_db()
        self.assertEqual(staff.designation, "Senior Librarian")

    def test_staff_profile_photo_upload_preview_and_authorization(self):
        administrator = User.objects.create_user(
            username="staff-photo-admin",
            password="test-password-not-used-in-production",
            role=User.Role.SCHOOL_ADMIN,
        )
        teacher = User.objects.create_user(
            username="staff-photo-teacher",
            password="test-password-not-used-in-production",
            role=User.Role.TEACHER,
        )
        image_buffer = BytesIO()
        Image.new("RGB", (1600, 900), color=(107, 74, 46)).save(image_buffer, format="PNG")
        photo = SimpleUploadedFile("staff.png", image_buffer.getvalue(), content_type="image/png")

        self.client.force_login(administrator)
        response = self.client.post(
            reverse("staff_create"),
            {
                "employee_id": "STAFF-PHOTO",
                "first_name": "Photo",
                "last_name": "Staff",
                "email": "",
                "phone": "",
                "designation": "Librarian",
                "department": "",
                "date_joined": "2026-04-01",
                "is_active": "on",
                "photo": photo,
            },
        )
        staff = Employee.objects.get(employee_id="STAFF-PHOTO")
        self.assertRedirects(response, reverse("staff"))
        self.assertRegex(staff.photo.name, r"^staff/[a-f0-9]{32}\.png$")
        staff_profile = self.client.get(reverse("staff_detail", kwargs={"pk": staff.pk}))
        self.assertEqual(staff_profile.status_code, 200)
        self.assertContains(staff_profile, "STAFF-PHOTO")
        self.assertContains(staff_profile, "data-profile-photo-preview")

        preview = self.client.get(reverse("staff_photo", kwargs={"pk": staff.pk}))
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview["Content-Type"], "image/png")
        self.assertEqual(preview["Cache-Control"], "private, no-store")
        try:
            preview_image = Image.open(BytesIO(b"".join(preview.streaming_content)))
            self.assertEqual(preview_image.size, (1600, 900))
        finally:
            preview.close()

        self.client.force_login(teacher)
        self.assertEqual(
            self.client.get(reverse("staff_photo", kwargs={"pk": staff.pk})).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse("staff_detail", kwargs={"pk": staff.pk})).status_code,
            403,
        )

    def test_teacher_profile_photo_upload_preview_and_authorization(self):
        administrator = User.objects.create_user(
            username="teacher-photo-admin",
            password="test-password-not-used-in-production",
            role=User.Role.SCHOOL_ADMIN,
        )
        teacher_user = User.objects.create_user(
            username="teacher-photo-account",
            password="test-password-not-used-in-production",
            role=User.Role.TEACHER,
        )
        staff = Employee.objects.create(
            employee_id="T-PHOTO",
            first_name="Photo",
            last_name="Teacher",
            designation="Teacher",
            user=teacher_user,
        )
        image_buffer = BytesIO()
        Image.new("RGB", (1200, 1600), color=(168, 132, 98)).save(image_buffer, format="PNG")
        photo = SimpleUploadedFile("teacher.png", image_buffer.getvalue(), content_type="image/png")

        self.client.force_login(administrator)
        response = self.client.post(
            reverse("teacher_create"),
            {
                "staff": staff.pk,
                "photo": photo,
                "qualification": "B.Ed",
                "specialization": "Science",
            },
        )
        teacher = Teacher.objects.get(staff=staff)
        self.assertRedirects(response, reverse("teachers"))
        self.assertRegex(teacher.photo.name, r"^teachers/[a-f0-9]{32}\.png$")
        teacher_profile = self.client.get(reverse("teacher_detail", kwargs={"pk": teacher.pk}))
        self.assertEqual(teacher_profile.status_code, 200)
        self.assertContains(teacher_profile, "T-PHOTO")
        self.assertContains(teacher_profile, "data-profile-photo-preview")

        preview = self.client.get(reverse("teacher_photo", kwargs={"pk": teacher.pk}))
        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview["Content-Type"], "image/png")
        try:
            preview_image = Image.open(BytesIO(b"".join(preview.streaming_content)))
            self.assertEqual(preview_image.size, (1200, 1600))
        finally:
            preview.close()

        self.client.force_login(teacher_user)
        self.assertEqual(
            self.client.get(reverse("teacher_photo", kwargs={"pk": teacher.pk})).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse("teacher_detail", kwargs={"pk": teacher.pk})).status_code,
            403,
        )

    def test_staff_and_teacher_detail_pages_show_default_avatar_without_photo(self):
        administrator = User.objects.create_user(
            username="profile-default-avatar-admin",
            password="test-password-not-used-in-production",
            role=User.Role.SCHOOL_ADMIN,
        )
        staff = Employee.objects.create(
            employee_id="STAFF-DEFAULT",
            first_name="Default",
            last_name="Staff",
            designation="Clerk",
        )
        teacher_employee = Employee.objects.create(
            employee_id="TEACHER-DEFAULT",
            first_name="Default",
            last_name="Teacher",
            designation="Teacher",
        )
        teacher = Teacher.objects.create(staff=teacher_employee)
        self.client.force_login(administrator)

        staff_response = self.client.get(reverse("staff_detail", args=[staff.pk]))
        teacher_response = self.client.get(reverse("teacher_detail", args=[teacher.pk]))

        self.assertContains(staff_response, "detail-avatar\">DS</span>")
        self.assertContains(teacher_response, "detail-avatar\">DT</span>")

    def test_parent_portal_and_student_detail_only_include_linked_children(self):
        parent = User.objects.create_user(
            username="parent",
            password="test-password-not-used-in-production",
            role=User.Role.PARENT,
        )
        other_student = Student.objects.create(
            admission_number="ES-3001",
            first_name="Other",
            last_name="Student",
            grade="Grade 8",
            guardian_name="Other Guardian",
            guardian_phone="9876543210",
        )
        ParentStudent.objects.create(parent=Parent.objects.create(user=parent), student=self.student)
        self.client.force_login(parent)

        response = self.client.get(reverse("my_portal"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.student.admission_number)
        self.assertNotContains(response, other_student.admission_number)
        self.assertEqual(
            self.client.get(reverse("student_detail", kwargs={"pk": other_student.pk})).status_code,
            404,
        )

    def test_student_account_is_limited_to_its_linked_profile_and_cannot_change_role(self):
        student_user = User.objects.create_user(
            username="student-account",
            password="test-password-not-used-in-production",
            role=User.Role.STUDENT,
        )
        self.student.user = student_user
        self.student.save()
        other_student = Student.objects.create(
            admission_number="ES-3002",
            first_name="Other",
            last_name="Student",
            grade="Grade 8",
            guardian_name="Other Guardian",
            guardian_phone="9876543210",
        )
        self.client.force_login(student_user)

        self.assertEqual(
            self.client.get(reverse("student_detail", kwargs={"pk": self.student.pk})).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(reverse("student_detail", kwargs={"pk": other_student.pk})).status_code,
            404,
        )
        self.client.post(
            reverse("profile"),
            {"first_name": "Aarav Updated", "last_name": "Shah", "email": "", "role": User.Role.ACCOUNTANT},
        )
        student_user.refresh_from_db()
        self.assertEqual(student_user.role, User.Role.STUDENT)
        self.assertEqual(student_user.first_name, "Aarav Updated")

    def test_teacher_student_access_requires_an_explicit_group_assignment(self):
        teacher = User.objects.create_user(
            username="assigned-teacher",
            password="test-password-not-used-in-production",
            role=User.Role.TEACHER,
        )
        self.student.section = "A"
        self.student.save()
        other_student = Student.objects.create(
            admission_number="ES-3003",
            first_name="Different",
            last_name="Group",
            grade="Grade 9",
            section="A",
            guardian_name="Guardian",
            guardian_phone="9876543210",
        )
        self.client.force_login(teacher)

        response = self.client.get(reverse("students"))
        self.assertNotContains(response, self.student.admission_number)
        self.assertNotContains(response, other_student.admission_number)

        TeacherGroupAssignment.objects.create(teacher=teacher, grade="Grade 8", section="A")
        response = self.client.get(reverse("students"))
        self.assertContains(response, self.student.admission_number)
        self.assertNotContains(response, other_student.admission_number)

    def test_inactive_account_cannot_sign_in(self):
        inactive_user = User.objects.create_user(
            username="inactive",
            password="test-password-not-used-in-production",
            is_active=False,
        )

        response = self.client.post(
            reverse("login"),
            {"username": inactive_user.username, "password": "test-password-not-used-in-production"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_user_can_sign_in_with_case_insensitive_official_email(self):
        user = User.objects.create_user(
            username="email-login",
            email="Email.Login@example.test",
            password="A-Strong-Login-Password-987!",
            role=User.Role.TEACHER,
        )

        response = self.client.post(
            reverse("login"),
            {
                "username": "EMAIL.LOGIN@EXAMPLE.TEST",
                "password": "A-Strong-Login-Password-987!",
            },
        )

        self.assertRedirects(response, reverse("dashboard"))
        self.assertEqual(int(self.client.session["_auth_user_id"]), user.pk)

    def test_role_login_destinations_and_logout(self):
        role_expectations = (
            (User.Role.STUDENT, "Student portal"),
            (User.Role.TEACHER, "Institution overview"),
            (User.Role.STAFF, "Staff workspace"),
            (User.Role.SCHOOL_ADMIN, "Institution overview"),
            (User.Role.SUPER_ADMIN, "Institution overview"),
        )
        for role, dashboard_marker in role_expectations:
            with self.subTest(role=role):
                user = User.objects.create_user(
                    username=f"role-{role}",
                    email=f"role-{role}@example.test",
                    password="A-Strong-Login-Password-987!",
                    role=role,
                )
                login_response = self.client.post(
                    reverse("login"),
                    {
                        "username": user.username,
                        "password": "A-Strong-Login-Password-987!",
                    },
                )
                self.assertRedirects(login_response, reverse("dashboard"))
                dashboard_response = self.client.get(reverse("dashboard"))
                self.assertContains(dashboard_response, dashboard_marker)
                if role == User.Role.STUDENT:
                    self.assertEqual(self.client.get(reverse("account_list")).status_code, 403)

                logout_response = self.client.post(reverse("logout"))
                self.assertRedirects(logout_response, reverse("login"))
                self.assertNotIn("_auth_user_id", self.client.session)

    def test_database_rejects_case_insensitive_duplicate_official_email(self):
        User.objects.create_user(
            username="unique-email-owner",
            email="Unique.Email@example.test",
            password="A-Strong-Login-Password-987!",
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                User.objects.create_user(
                    username="duplicate-email-owner",
                    email="UNIQUE.EMAIL@EXAMPLE.TEST",
                    password="Another-Strong-Password-987!",
                )

    def test_staff_lands_on_a_private_staff_dashboard(self):
        user = User.objects.create_user(
            username="staff-dashboard",
            password="A-Strong-Login-Password-987!",
            role=User.Role.STAFF,
        )
        employee = Employee.objects.create(
            employee_id="STAFF-DASH-01",
            first_name="Sam",
            last_name="Staff",
            designation="Registrar",
        )
        employee.user = user
        employee.save(update_fields=["user", "updated_at"])
        self.client.force_login(user)

        response = self.client.get(reverse("dashboard"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Staff workspace")
        self.assertContains(response, "STAFF-DASH-01")
        self.assertNotContains(response, "Recently added students")
        self.assertNotContains(response, "Fee payments")

    def test_first_login_is_blocked_until_password_is_changed(self):
        user = User.objects.create_user(
            username="first-login",
            email="first.login@example.test",
            password="Temporary-Password-987!",
            role=User.Role.STAFF,
            must_change_password=True,
        )
        login_response = self.client.post(
            reverse("login"),
            {
                "username": user.username,
                "password": "Temporary-Password-987!",
            },
        )
        self.assertRedirects(login_response, reverse("password_change"))

        blocked_response = self.client.get(reverse("dashboard"))
        self.assertRedirects(blocked_response, reverse("password_change"))
        self.assertEqual(self.client.get(reverse("password_change")).status_code, 200)

        change_response = self.client.post(
            reverse("password_change"),
            {
                "old_password": "Temporary-Password-987!",
                "new_password1": "Personal-Password-4826!",
                "new_password2": "Personal-Password-4826!",
            },
        )
        self.assertRedirects(change_response, reverse("password_change_done"))
        user.refresh_from_db()
        self.assertFalse(user.must_change_password)
        self.assertTrue(user.check_password("Personal-Password-4826!"))
        self.assertEqual(self.client.get(reverse("dashboard")).status_code, 200)

    def test_repeated_failed_sign_ins_are_rate_limited(self):
        user = User.objects.create_user(
            username="throttled-login",
            password="A-Strong-Login-Password-987!",
        )
        for _ in range(5):
            response = self.client.post(
                reverse("login"),
                {"username": user.username, "password": "incorrect-password"},
            )
            self.assertEqual(response.status_code, 200)

        blocked_response = self.client.post(
            reverse("login"),
            {
                "username": user.username,
                "password": "A-Strong-Login-Password-987!",
            },
        )
        self.assertEqual(blocked_response.status_code, 200)
        self.assertContains(blocked_response, "Too many unsuccessful sign-in attempts")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(
            ActivityLog.objects.filter(action="auth.login_failed").count(),
            5,
        )

    def test_user_can_change_password(self):
        user = User.objects.create_user(
            username="password-change",
            password="old-password-not-for-production",
        )
        self.client.force_login(user)

        response = self.client.post(
            reverse("password_change"),
            {
                "old_password": "old-password-not-for-production",
                "new_password1": "A completely new password 9274!",
                "new_password2": "A completely new password 9274!",
            },
        )

        self.assertRedirects(response, reverse("password_change_done"))
        user.refresh_from_db()
        self.assertTrue(user.check_password("A completely new password 9274!"))

    def test_password_reset_sends_email_for_active_user(self):
        User.objects.create_user(
            username="password-reset",
            email="reset@example.com",
            password="old-password-not-for-production",
        )

        response = self.client.post(reverse("password_reset"), {"email": "reset@example.com"})

        self.assertRedirects(response, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn("password/reset/", mail.outbox[0].body)

    def test_password_reset_link_sets_password_and_clears_first_login_requirement(self):
        user = User.objects.create_user(
            username="first-reset",
            email="first.reset@example.test",
            password="Temporary-Password-987!",
            must_change_password=True,
        )
        self.client.post(reverse("password_reset"), {"email": user.email})
        reset_link = next(
            part for part in mail.outbox[0].body.split() if "/password/reset/" in part
        )

        response = self.client.get(reset_link)
        if response.status_code == 302:
            response = self.client.get(response.url)
        self.assertContains(response, "Choose a new password")
        reset_path = response.request["PATH_INFO"]
        response = self.client.post(
            reset_path,
            {
                "new_password1": "Reset-Personal-Password-4738!",
                "new_password2": "Reset-Personal-Password-4738!",
            },
        )

        self.assertRedirects(response, reverse("password_reset_complete"))
        user.refresh_from_db()
        self.assertFalse(user.must_change_password)
        self.assertTrue(user.check_password("Reset-Personal-Password-4738!"))
        reused_link_response = self.client.get(reset_link)
        self.assertContains(reused_link_response, "This reset link has expired")

    def test_password_reset_pages_render(self):
        reset_response = self.client.get(reverse("password_reset"))
        done_response = self.client.get(reverse("password_reset_done"))
        invalid_link_response = self.client.get(
            reverse("password_reset_confirm", kwargs={"uidb64": "invalid", "token": "invalid"})
        )

        self.assertEqual(reset_response.status_code, 200)
        self.assertContains(reset_response, "Send reset link")
        self.assertEqual(done_response.status_code, 200)
        self.assertEqual(invalid_link_response.status_code, 200)
        self.assertContains(invalid_link_response, "This reset link has expired")

    def test_profile_and_password_change_pages_render_for_authenticated_user(self):
        user = User.objects.create_user(
            username="profile-pages",
            password="test-password-not-used-in-production",
            role=User.Role.TEACHER,
        )
        self.client.force_login(user)

        profile_response = self.client.get(reverse("profile"))
        password_response = self.client.get(reverse("password_change"))

        self.assertEqual(profile_response.status_code, 200)
        self.assertContains(profile_response, "My profile")
        self.assertEqual(password_response.status_code, 200)
        self.assertContains(password_response, "Change password")
