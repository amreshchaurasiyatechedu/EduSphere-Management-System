from datetime import datetime, time, timedelta
from decimal import Decimal
from getpass import getpass

from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.academics.models import (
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
from apps.academics.services import save_timetable_entry
from apps.communication.models import Event, Notice
from apps.finance.models import FeeCategory, FeeStructure, StudentFee
from apps.finance.services import record_payment
from school.models import (
    Attendance,
    Department,
    Employee,
    Parent,
    ParentStudent,
    Student,
    Teacher,
    TeacherGroupAssignment,
    User,
)


STUDENT_NAMES = [
    ("Aarav", "Shah"),
    ("Anaya", "Patel"),
    ("Vivaan", "Rao"),
    ("Diya", "Mehta"),
    ("Advik", "Nair"),
    ("Ira", "Kapoor"),
    ("Arjun", "Iyer"),
    ("Saanvi", "Desai"),
    ("Reyansh", "Joshi"),
    ("Myra", "Verma"),
    ("Kabir", "Malhotra"),
    ("Aadhya", "Kulkarni"),
    ("Vihaan", "Reddy"),
    ("Kiara", "Bose"),
    ("Ishaan", "Saxena"),
    ("Anvi", "Menon"),
    ("Rudra", "Chopra"),
    ("Sara", "Pillai"),
    ("Dhruv", "Sethi"),
    ("Tara", "Ghosh"),
]

PARENT_NAMES = [
    ("Meera", "Shah"),
    ("Rohan", "Patel"),
    ("Kavita", "Rao"),
    ("Suresh", "Mehta"),
    ("Nisha", "Nair"),
    ("Amit", "Kapoor"),
    ("Lakshmi", "Iyer"),
    ("Kunal", "Desai"),
    ("Pooja", "Joshi"),
    ("Vikram", "Verma"),
]

SUBJECTS = [
    ("DEMO-MATH", "Mathematics"),
    ("DEMO-SCI", "Science"),
    ("DEMO-ENG", "English"),
    ("DEMO-HIST", "History"),
    ("DEMO-COMP", "Computer Studies"),
]


class Command(BaseCommand):
    help = "Create realistic, linked EduSphere demonstration records for local development."

    def add_arguments(self, parser):
        parser.add_argument(
            "--password",
            help="Password for newly created demo accounts. Prefer the secure interactive prompt.",
        )

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Sample data can only be generated when DEBUG=True.")

        password = options.get("password") or self._prompt_for_password()
        try:
            validate_password(password)
        except ValidationError as error:
            raise CommandError("; ".join(error.messages)) from error

        with transaction.atomic():
            users = self._create_admin_users(password)
            teachers = self._create_teachers(password)
            parents = self._create_parents(password)
            session = self._create_session()
            classrooms, sections, rooms = self._create_classes(session, teachers)
            subjects = self._create_subjects()
            students = self._create_students(password, parents, classrooms, sections)
            self._create_subject_assignments(sections, subjects, teachers)
            self._create_attendance(students, users["school_admin"])
            self._create_fees(session, classrooms, students, users["school_admin"])
            self._create_examinations(session, sections, subjects, students)
            self._create_timetable(sections, subjects, teachers, rooms)
            self._create_notices_and_events(sections[0], users["school_admin"])

        self.stdout.write(self.style.SUCCESS(
            "EduSphere demonstration data is ready: 2 administrators, 5 teachers, "
            "20 students, 10 parents, 4 sections, attendance, fees, exams, timetables, "
            "notices, and events."
        ))
        self.stdout.write("Demo usernames use the prefixes demo.admin, demo.teacher, demo.student, and demo.parent.")
        self.stdout.write("New demo accounts use the password entered for this run; existing passwords are unchanged.")

    def _prompt_for_password(self):
        try:
            password = getpass("Password for newly created demo accounts: ")
            confirmation = getpass("Confirm demo password: ")
        except (EOFError, OSError) as error:
            raise CommandError("Provide --password when running without an interactive terminal.") from error
        if password != confirmation:
            raise CommandError("The passwords did not match.")
        if not password:
            raise CommandError("The demo password cannot be empty.")
        return password

    def _get_or_create_user(self, username, password, *, role, first_name, last_name, email, superuser=False):
        user, created = User.objects.get_or_create(
            username=username,
            defaults={
                "role": role,
                "first_name": first_name,
                "last_name": last_name,
                "email": email,
                "is_staff": superuser,
                "is_superuser": superuser,
            },
        )
        if created:
            user.set_password(password)
            user.save(update_fields=["password"])
        elif user.role != role or user.is_superuser != superuser:
            raise CommandError(
                f"Username {username!r} already exists with a different role or privilege level."
            )
        return user

    def _create_admin_users(self, password):
        super_admin = self._get_or_create_user(
            "demo.superadmin",
            password,
            role=User.Role.SUPER_ADMIN,
            first_name="Demo",
            last_name="Super Admin",
            email="demo.superadmin@example.test",
            superuser=True,
        )
        school_admin = self._get_or_create_user(
            "demo.admin",
            password,
            role=User.Role.SCHOOL_ADMIN,
            first_name="Demo",
            last_name="School Admin",
            email="demo.admin@example.test",
        )
        return {"super_admin": super_admin, "school_admin": school_admin}

    def _create_teachers(self, password):
        teachers = []
        for index, (first_name, last_name) in enumerate(
            [
                ("Asha", "Sharma"),
                ("Rahul", "Menon"),
                ("Neha", "Gupta"),
                ("Farhan", "Khan"),
                ("Ritu", "Das"),
            ],
            start=1,
        ):
            username = f"demo.teacher{index}"
            user = self._get_or_create_user(
                username,
                password,
                role=User.Role.TEACHER,
                first_name=first_name,
                last_name=last_name,
                email=f"{username}@example.test",
            )
            department, _ = Department.objects.get_or_create(
                name=SUBJECTS[index - 1][1],
                defaults={"code": f"DEMO-DEP-{index}"},
            )
            employee, _ = Employee.objects.get_or_create(
                employee_id=f"DEMO-TCH-{index:03d}",
                defaults={
                    "first_name": first_name,
                    "last_name": last_name,
                    "email": user.email,
                    "phone": f"+91-90000-{index:00000d}",
                    "designation": "Teacher",
                    "department": department,
                    "user": user,
                    "date_joined": timezone.localdate() - timedelta(days=365 * index),
                },
            )
            if employee.user_id != user.pk:
                raise CommandError(f"Demo employee {employee.employee_id} is linked to another account.")
            teacher, _ = Teacher.objects.get_or_create(
                staff=employee,
                defaults={
                    "qualification": "Bachelor of Education",
                    "specialization": SUBJECTS[index - 1][1],
                },
            )
            teachers.append(teacher)
        return teachers

    def _create_parents(self, password):
        parents = []
        for index, (first_name, last_name) in enumerate(PARENT_NAMES, start=1):
            username = f"demo.parent{index:02d}"
            user = self._get_or_create_user(
                username,
                password,
                role=User.Role.PARENT,
                first_name=first_name,
                last_name=last_name,
                email=f"{username}@example.test",
            )
            parent, _ = Parent.objects.get_or_create(
                user=user,
                defaults={
                    "phone": f"+91-91000-{index:00000d}",
                    "address": f"{100 + index} Sample Road, Demo City",
                },
            )
            parents.append(parent)
        return parents

    def _create_session(self):
        today = timezone.localdate()
        start_year = today.year if today.month >= 4 else today.year - 1
        end_year = start_year + 1
        session, _ = AcademicSession.objects.get_or_create(
            name=f"Demo Academic Session {start_year}-{end_year % 100:02d}",
            defaults={
                "start_date": datetime(start_year, 4, 1).date(),
                "end_date": datetime(end_year, 3, 31).date(),
                "is_current": False,
            },
        )
        return session

    def _create_classes(self, session, teachers):
        classrooms = []
        sections = []
        rooms = []
        for class_index, grade in enumerate(("Grade 6", "Grade 7")):
            classroom, _ = ClassRoom.objects.get_or_create(
                session=session,
                name=grade,
                defaults={"capacity": 30},
            )
            classrooms.append(classroom)
            for section_index, section_name in enumerate(("A", "B")):
                teacher = teachers[(class_index * 2 + section_index) % len(teachers)]
                section, _ = Section.objects.get_or_create(
                    classroom=classroom,
                    name=section_name,
                    defaults={"class_teacher": teacher, "capacity": 20},
                )
                sections.append(section)
                TeacherGroupAssignment.objects.get_or_create(
                    teacher=teacher.staff.user,
                    grade=grade,
                    section=section_name,
                )
                room, _ = Room.objects.get_or_create(
                    building="Demo Building",
                    name=f"{grade.split()[-1]}{section_name}",
                    defaults={"capacity": 25},
                )
                rooms.append(room)
        return classrooms, sections, rooms

    def _create_subjects(self):
        subjects = []
        for code, name in SUBJECTS:
            subject, _ = Subject.objects.get_or_create(
                code=code,
                defaults={"name": name, "description": f"Demonstration {name.lower()} curriculum."},
            )
            if subject.name != name:
                raise CommandError(f"Subject code {code!r} already belongs to a different subject.")
            subjects.append(subject)
        return subjects

    def _create_students(self, password, parents, classrooms, sections):
        students = []
        for index, (first_name, last_name) in enumerate(STUDENT_NAMES):
            parent_index = index // 2
            parent = parents[parent_index]
            user = self._get_or_create_user(
                f"demo.student{index + 1:03d}",
                password,
                role=User.Role.STUDENT,
                first_name=first_name,
                last_name=last_name,
                email=f"demo.student{index + 1:03d}@example.test",
            )
            class_index = index // 10
            section_index = (index % 10) // 5
            classroom = classrooms[class_index]
            section = sections[class_index * 2 + section_index]
            student, _ = Student.objects.get_or_create(
                admission_number=f"DEMO-{index + 1:04d}",
                defaults={
                    "first_name": first_name,
                    "last_name": last_name,
                    "email": user.email,
                    "date_of_birth": datetime(2012 + class_index, (index % 12) + 1, (index % 27) + 1).date(),
                    "grade": classroom.name,
                    "section": section.name,
                    "guardian_name": parent.user.get_full_name(),
                    "guardian_phone": parent.phone,
                    "user": user,
                    "admitted_on": timezone.localdate() - timedelta(days=30 + index),
                    "status": Student.Status.ENROLLED,
                },
            )
            if student.user_id != user.pk:
                raise CommandError(f"Demo student {student.admission_number} is linked to another account.")

            enrollment, created = Enrollment.objects.get_or_create(
                student=student,
                section=section,
                defaults={"enrolled_on": student.admitted_on, "status": Enrollment.Status.ENROLLED},
            )
            if created:
                enrollment.full_clean()
                enrollment.save()
            elif enrollment.status != Enrollment.Status.ENROLLED:
                raise CommandError(f"Demo student {student.admission_number} has a non-active enrollment.")

            ParentStudent.objects.get_or_create(
                parent=parent,
                student=student,
                defaults={"relationship": "Parent/Guardian"},
            )
            students.append(student)
        return students

    def _create_subject_assignments(self, sections, subjects, teachers):
        for section in sections:
            for subject_index, subject in enumerate(subjects):
                SubjectAssignment.objects.get_or_create(
                    teacher=teachers[subject_index],
                    section=section,
                    subject=subject,
                )

    def _create_attendance(self, students, marked_by):
        today = timezone.localdate()
        school_days = []
        day = today
        while len(school_days) < 10:
            if day.weekday() < 5:
                school_days.append(day)
            day -= timedelta(days=1)

        statuses = list(Attendance.Status.values)
        for student_index, student in enumerate(students):
            for day_index, attendance_date in enumerate(school_days):
                Attendance.objects.get_or_create(
                    student=student,
                    date=attendance_date,
                    defaults={
                        "status": statuses[(student_index + day_index) % len(statuses)],
                        "marked_by": marked_by,
                        "note": "",
                    },
                )

    def _create_fees(self, session, classrooms, students, recorded_by):
        today = timezone.localdate()
        categories = []
        for code, name, amount in (
            ("DEMO-TUITION", "Tuition", Decimal("45000.00")),
            ("DEMO-TECH", "Technology", Decimal("5000.00")),
            ("DEMO-ACT", "Activities", Decimal("3000.00")),
        ):
            category, _ = FeeCategory.objects.get_or_create(
                code=code,
                defaults={"name": name, "description": f"Demonstration {name.lower()} fee."},
            )
            if category.name != name:
                raise CommandError(f"Fee category code {code!r} already belongs to a different category.")
            categories.append((category, amount))

        fee_structures = {}
        for classroom in classrooms:
            for category, amount in categories:
                structure, _ = FeeStructure.objects.get_or_create(
                    session=session,
                    classroom=classroom,
                    category=category,
                    defaults={
                        "amount": amount,
                        "due_date": today + timedelta(days=30),
                        "description": f"{category.name} for {classroom.name}",
                    },
                )
                fee_structures[(classroom.pk, category.pk)] = structure

        for student_index, student in enumerate(students):
            classroom = student.enrollments.select_related("section__classroom").get(
                status=Enrollment.Status.ENROLLED
            ).section.classroom
            for fee_index, (category, _) in enumerate(categories):
                structure = fee_structures[(classroom.pk, category.pk)]
                student_fee, _ = StudentFee.objects.get_or_create(
                    student=student,
                    fee_structure=structure,
                    defaults={"due_date": structure.due_date},
                )
                if student_fee.payments.exists():
                    continue
                payment_pattern = (student_index + fee_index) % 4
                if payment_pattern == 2:
                    continue
                if payment_pattern == 0:
                    amount = student_fee.total_due
                else:
                    amount = (student_fee.total_due / Decimal("2")).quantize(Decimal("0.01"))
                record_payment(
                    student_fee_id=student_fee.pk,
                    amount=amount,
                    payment_date=today - timedelta(days=(student_index + fee_index) % 20),
                    method="cash" if student_index % 2 == 0 else "bank_transfer",
                    recorded_by=recorded_by,
                    note="Demonstration payment",
                )

    def _create_examinations(self, session, sections, subjects, students):
        today = timezone.localdate()
        exam_date = max(session.start_date, today - timedelta(days=15))
        exam_date = min(exam_date, session.end_date)
        examination, _ = Examination.objects.get_or_create(
            session=session,
            name="Demonstration Midterm Examination",
            defaults={
                "starts_on": exam_date,
                "ends_on": min(exam_date + timedelta(days=4), session.end_date),
                "status": Examination.Status.COMPLETED,
            },
        )

        for section_index, section in enumerate(sections):
            enrolled_students = [
                student
                for student in students
                if student.enrollments.filter(section=section, status=Enrollment.Status.ENROLLED).exists()
            ]
            for subject_index, subject in enumerate(subjects):
                schedule, created = ExamSchedule.objects.get_or_create(
                    examination=examination,
                    section=section,
                    subject=subject,
                    defaults={
                        "scheduled_at": timezone.make_aware(
                            datetime.combine(
                                min(exam_date + timedelta(days=subject_index), examination.ends_on),
                                time(9 + subject_index, 0),
                            )
                        ),
                        "duration_minutes": 60,
                        "maximum_marks": Decimal("100.00"),
                    },
                )
                if created:
                    schedule.full_clean()
                    schedule.save()
                for student_index, student in enumerate(enrolled_students):
                    marks = Decimal(55 + ((student_index * 7 + subject_index * 3 + section_index) % 46))
                    grade = "A" if marks >= 85 else "B" if marks >= 70 else "C"
                    result, created = Result.objects.get_or_create(
                        exam_schedule=schedule,
                        student=student,
                        defaults={
                            "marks_obtained": marks,
                            "grade": grade,
                            "is_published": True,
                        },
                    )
                    if created:
                        result.full_clean()
                        result.save()

    def _create_timetable(self, sections, subjects, teachers, rooms):
        for section_index, section in enumerate(sections):
            room = rooms[section_index]
            for subject_index, subject in enumerate(subjects):
                entry = Timetable(
                    section=section,
                    subject=subject,
                    teacher=teachers[subject_index],
                    room=room,
                    weekday=(section_index + subject_index) % 5,
                    starts_at=time(8 + subject_index, 0),
                    ends_at=time(9 + subject_index, 0),
                )
                if not Timetable.objects.filter(
                    section=entry.section,
                    weekday=entry.weekday,
                    starts_at=entry.starts_at,
                ).exists():
                    save_timetable_entry(entry)

    def _create_notices_and_events(self, section, created_by):
        now = timezone.now()
        Notice.objects.get_or_create(
            title="Welcome to the Demo Academy",
            created_by=created_by,
            defaults={
                "body": "This notice is sample content generated for local development.",
                "publish_at": now,
                "expires_at": now + timedelta(days=30),
                "is_published": True,
            },
        )
        Notice.objects.get_or_create(
            title="Grade 6 Section A Reminder",
            created_by=created_by,
            defaults={
                "body": "Please review the upcoming class activities in the demonstration portal.",
                "section": section,
                "publish_at": now,
                "is_published": True,
            },
        )
        event_start = now + timedelta(days=7)
        Event.objects.get_or_create(
            title="Demo Academy Science Fair",
            created_by=created_by,
            defaults={
                "description": "A sample school event for the local demonstration environment.",
                "starts_at": event_start,
                "ends_at": event_start + timedelta(hours=3),
                "location": "Demo Building Auditorium",
                "is_published": True,
            },
        )
