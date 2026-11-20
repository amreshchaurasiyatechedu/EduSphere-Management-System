from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.academics.models import AcademicSession, ClassRoom, Enrollment, Section
from school.models import FeePayment, Student, User

from .models import FeeCategory, FeeStructure, StudentFee
from .services import record_payment


class StudentFeeTests(TestCase):
    def setUp(self):
        session = AcademicSession.objects.create(
            name="2026-27",
            start_date=date(2026, 4, 1),
            end_date=date(2027, 3, 31),
        )
        classroom = ClassRoom.objects.create(session=session, name="Grade 8")
        section = Section.objects.create(classroom=classroom, name="A")
        self.student = Student.objects.create(
            admission_number="F-100",
            first_name="Fee",
            last_name="Student",
            grade="Grade 8",
            guardian_name="Guardian",
            guardian_phone="1234567890",
        )
        Enrollment.objects.create(student=self.student, section=section)
        category = FeeCategory.objects.create(name="Tuition", code="TUITION")
        structure = FeeStructure.objects.create(
            session=session,
            classroom=classroom,
            category=category,
            amount=Decimal("1000.00"),
            due_date=date(2026, 5, 1),
        )
        self.student_fee = StudentFee.objects.create(student=self.student, fee_structure=structure)
        self.accountant = User.objects.create_user(username="fee-accountant", role=User.Role.ACCOUNTANT)

    def test_partial_payments_update_balance_and_status(self):
        record_payment(
            student_fee_id=self.student_fee.pk,
            amount=Decimal("400.00"),
            payment_date=date(2026, 4, 15),
            method="cash",
            recorded_by=self.accountant,
        )

        self.student_fee.refresh_from_db()
        self.assertEqual(self.student_fee.amount_paid, Decimal("400.00"))
        self.assertEqual(self.student_fee.balance_due, Decimal("600.00"))
        self.assertEqual(self.student_fee.status, "partial")

    def test_payment_service_rejects_overpayment(self):
        with self.assertRaises(ValidationError):
            record_payment(
                student_fee_id=self.student_fee.pk,
                amount=Decimal("1000.01"),
                payment_date=date(2026, 4, 15),
                method="cash",
                recorded_by=self.accountant,
            )

    def test_payment_model_validates_assignment_and_database_rejects_negative_amounts(self):
        with self.assertRaises(ValidationError):
            FeePayment(
                student=self.student,
                student_fee=self.student_fee,
                fee_type="Tuition",
                amount=Decimal("1000.01"),
                payment_date=date(2026, 4, 15),
            ).full_clean()

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                FeePayment.objects.create(
                    student=self.student,
                    fee_type="Invalid",
                    amount=Decimal("-1.00"),
                    payment_date=date(2026, 4, 15),
                )
