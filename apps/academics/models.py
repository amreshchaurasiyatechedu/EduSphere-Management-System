from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class TimestampedModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class AcademicSession(TimestampedModel):
    name = models.CharField(max_length=40, unique=True)
    start_date = models.DateField()
    end_date = models.DateField()
    is_current = models.BooleanField(default=False)
    current_key = models.CharField(max_length=8, unique=True, null=True, blank=True, editable=False)

    class Meta:
        ordering = ["-start_date"]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_date__gte=F("start_date")),
                name="academic_session_dates_valid",
            ),
            models.CheckConstraint(
                condition=(Q(is_current=True, current_key="current") | Q(is_current=False, current_key__isnull=True)),
                name="academic_session_current_key_valid",
            ),
        ]

    def clean(self):
        self.current_key = "current" if self.is_current else None
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError({"end_date": "The session end date must not precede its start date."})

    def save(self, *args, **kwargs):
        self.current_key = "current" if self.is_current else None
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class ClassRoom(TimestampedModel):
    session = models.ForeignKey(AcademicSession, on_delete=models.PROTECT, related_name="classrooms")
    name = models.CharField(max_length=60)
    capacity = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["session__start_date", "name"]
        constraints = [
            models.UniqueConstraint(fields=["session", "name"], name="unique_session_classroom"),
            models.CheckConstraint(
                condition=Q(capacity__isnull=True) | Q(capacity__gt=0),
                name="classroom_capacity_positive",
            ),
        ]
        indexes = [models.Index(fields=["session", "name"], name="classroom_session_name_idx")]

    def __str__(self):
        return f"{self.name} · {self.session.name}"


class Room(TimestampedModel):
    building = models.CharField(max_length=80, blank=True)
    name = models.CharField(max_length=40)
    capacity = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["building", "name"]
        constraints = [
            models.UniqueConstraint(fields=["building", "name"], name="unique_physical_room"),
            models.CheckConstraint(
                condition=Q(capacity__isnull=True) | Q(capacity__gt=0),
                name="room_capacity_positive",
            ),
        ]

    def __str__(self):
        return f"{self.building} · {self.name}" if self.building else self.name


class Section(TimestampedModel):
    classroom = models.ForeignKey(ClassRoom, on_delete=models.PROTECT, related_name="sections")
    name = models.CharField(max_length=20)
    class_teacher = models.ForeignKey(
        "school.Teacher",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="lead_sections",
    )
    capacity = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["classroom__name", "name"]
        constraints = [
            models.UniqueConstraint(fields=["classroom", "name"], name="unique_classroom_section"),
            models.CheckConstraint(
                condition=Q(capacity__isnull=True) | Q(capacity__gt=0),
                name="section_capacity_positive",
            ),
        ]
        indexes = [models.Index(fields=["classroom", "name"], name="section_class_name_idx")]

    def __str__(self):
        return f"{self.classroom.name} · {self.name}"


class Subject(TimestampedModel):
    code = models.CharField(max_length=24, unique=True)
    name = models.CharField(max_length=100, unique=True)
    description = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"{self.name} ({self.code})"


class Enrollment(TimestampedModel):
    class Status(models.TextChoices):
        ENROLLED = "enrolled", "Enrolled"
        COMPLETED = "completed", "Completed"
        WITHDRAWN = "withdrawn", "Withdrawn"

    student = models.ForeignKey("school.Student", on_delete=models.PROTECT, related_name="enrollments")
    section = models.ForeignKey(Section, on_delete=models.PROTECT, related_name="enrollments")
    enrolled_on = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ENROLLED)

    class Meta:
        ordering = ["section__classroom__session__start_date", "student__last_name"]
        constraints = [
            models.UniqueConstraint(fields=["student", "section"], name="unique_student_section_enrollment"),
        ]
        indexes = [
            models.Index(fields=["section", "status"], name="enrollment_section_status_idx"),
            models.Index(fields=["student", "status"], name="enrollment_student_status_idx"),
        ]

    def clean(self):
        if self.status == self.Status.ENROLLED and self.student_id and self.section_id:
            session_id = self.section.classroom.session_id
            other_enrollment = Enrollment.objects.filter(
                student_id=self.student_id,
                section__classroom__session_id=session_id,
                status=self.Status.ENROLLED,
            ).exclude(pk=self.pk)
            if other_enrollment.exists():
                raise ValidationError("A student can have only one active section in an academic session.")

    def __str__(self):
        return f"{self.student} · {self.section}"


class SubjectAssignment(TimestampedModel):
    teacher = models.ForeignKey("school.Teacher", on_delete=models.PROTECT, related_name="subject_assignments")
    section = models.ForeignKey(Section, on_delete=models.PROTECT, related_name="subject_assignments")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="section_assignments")

    class Meta:
        ordering = ["section__classroom__name", "subject__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["teacher", "section", "subject"],
                name="unique_teacher_section_subject",
            ),
        ]
        indexes = [models.Index(fields=["section", "subject"], name="subject_section_idx")]

    def __str__(self):
        return f"{self.subject} · {self.section} · {self.teacher}"


class Examination(TimestampedModel):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        COMPLETED = "completed", "Completed"

    session = models.ForeignKey(AcademicSession, on_delete=models.PROTECT, related_name="examinations")
    name = models.CharField(max_length=100)
    starts_on = models.DateField()
    ends_on = models.DateField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)

    class Meta:
        ordering = ["-starts_on", "name"]
        constraints = [
            models.UniqueConstraint(fields=["session", "name"], name="unique_session_examination"),
            models.CheckConstraint(
                condition=Q(ends_on__gte=F("starts_on")),
                name="examination_dates_valid",
            ),
        ]
        indexes = [models.Index(fields=["session", "starts_on"], name="exam_session_start_idx")]

    def clean(self):
        if self.starts_on and self.ends_on and self.ends_on < self.starts_on:
            raise ValidationError({"ends_on": "The examination end date must not precede its start date."})

    def __str__(self):
        return f"{self.name} · {self.session.name}"


class ExamSchedule(TimestampedModel):
    examination = models.ForeignKey(Examination, on_delete=models.CASCADE, related_name="schedules")
    section = models.ForeignKey(Section, on_delete=models.PROTECT, related_name="exam_schedules")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="exam_schedules")
    room = models.ForeignKey(Room, on_delete=models.SET_NULL, null=True, blank=True, related_name="exam_schedules")
    scheduled_at = models.DateTimeField()
    duration_minutes = models.PositiveSmallIntegerField(validators=[MinValueValidator(1)])
    maximum_marks = models.DecimalField(max_digits=7, decimal_places=2, validators=[MinValueValidator(0.01)])

    class Meta:
        ordering = ["scheduled_at", "section__classroom__name"]
        constraints = [
            models.UniqueConstraint(
                fields=["examination", "section", "subject"],
                name="unique_exam_section_subject",
            ),
            models.CheckConstraint(
                condition=Q(duration_minutes__gt=0),
                name="exam_duration_positive",
            ),
            models.CheckConstraint(
                condition=Q(maximum_marks__gt=0),
                name="exam_max_marks_positive",
            ),
        ]
        indexes = [models.Index(fields=["scheduled_at", "section"], name="exam_time_section_idx")]

    def clean(self):
        if (
            self.examination_id
            and self.section_id
            and self.examination.session_id != self.section.classroom.session_id
        ):
            raise ValidationError({"section": "The section and examination must belong to the same academic session."})

    def __str__(self):
        return f"{self.examination.name} · {self.subject} · {self.section}"


class Result(TimestampedModel):
    exam_schedule = models.ForeignKey(ExamSchedule, on_delete=models.CASCADE, related_name="results")
    student = models.ForeignKey("school.Student", on_delete=models.PROTECT, related_name="exam_results")
    marks_obtained = models.DecimalField(max_digits=7, decimal_places=2, validators=[MinValueValidator(0)])
    grade = models.CharField(max_length=8, blank=True)
    is_published = models.BooleanField(default=False)

    class Meta:
        ordering = ["exam_schedule__subject__name", "student__last_name"]
        constraints = [
            models.UniqueConstraint(fields=["exam_schedule", "student"], name="unique_student_exam_result"),
            models.CheckConstraint(condition=Q(marks_obtained__gte=0), name="result_marks_nonnegative"),
        ]
        indexes = [models.Index(fields=["student", "is_published"], name="result_student_published_idx")]

    def clean(self):
        if self.exam_schedule_id and self.marks_obtained is not None:
            if self.marks_obtained > self.exam_schedule.maximum_marks:
                raise ValidationError(
                    {"marks_obtained": "Obtained marks cannot exceed the scheduled maximum marks."}
                )
            if self.student_id and not Enrollment.objects.filter(
                student_id=self.student_id,
                section_id=self.exam_schedule.section_id,
                status=Enrollment.Status.ENROLLED,
            ).exists():
                raise ValidationError({"student": "The student is not actively enrolled in this examination section."})

    def __str__(self):
        return f"{self.student} · {self.exam_schedule}"


class Timetable(TimestampedModel):
    class Weekday(models.IntegerChoices):
        MONDAY = 0, "Monday"
        TUESDAY = 1, "Tuesday"
        WEDNESDAY = 2, "Wednesday"
        THURSDAY = 3, "Thursday"
        FRIDAY = 4, "Friday"
        SATURDAY = 5, "Saturday"
        SUNDAY = 6, "Sunday"

    section = models.ForeignKey(Section, on_delete=models.CASCADE, related_name="timetable_entries")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="timetable_entries")
    teacher = models.ForeignKey("school.Teacher", on_delete=models.PROTECT, related_name="timetable_entries")
    room = models.ForeignKey(Room, on_delete=models.PROTECT, related_name="timetable_entries")
    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices)
    starts_at = models.TimeField()
    ends_at = models.TimeField()
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["weekday", "starts_at", "section__classroom__name"]
        constraints = [
            models.CheckConstraint(condition=Q(ends_at__gt=F("starts_at")), name="timetable_period_valid"),
            models.UniqueConstraint(
                fields=["section", "weekday", "starts_at"],
                name="unique_section_timetable_start",
            ),
        ]
        indexes = [
            models.Index(fields=["teacher", "weekday", "starts_at"], name="timetable_teacher_time_idx"),
            models.Index(fields=["room", "weekday", "starts_at"], name="timetable_room_time_idx"),
        ]

    def clean(self):
        if self.starts_at is None or self.ends_at is None:
            return
        if self.starts_at >= self.ends_at:
            raise ValidationError({"ends_at": "The period end time must be after its start time."})
        if not self.is_active:
            return
        if self.section_id and self.subject_id and self.teacher_id and not SubjectAssignment.objects.filter(
            section_id=self.section_id,
            subject_id=self.subject_id,
            teacher_id=self.teacher_id,
        ).exists():
            raise ValidationError("Assign this teacher to the subject and section before scheduling the period.")
        overlaps = Timetable.objects.filter(
            weekday=self.weekday,
            is_active=True,
            starts_at__lt=self.ends_at,
            ends_at__gt=self.starts_at,
        ).exclude(pk=self.pk)
        if overlaps.filter(section_id=self.section_id).exists():
            raise ValidationError("This section already has a timetable entry during the selected period.")
        if overlaps.filter(teacher_id=self.teacher_id).exists():
            raise ValidationError({"teacher": "This teacher is already scheduled during the selected period."})
        if overlaps.filter(room_id=self.room_id).exists():
            raise ValidationError({"room": "This room is already allocated during the selected period."})

    def __str__(self):
        return f"{self.get_weekday_display()} · {self.starts_at:%H:%M} · {self.section}"
