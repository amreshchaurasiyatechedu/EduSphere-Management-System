from django import forms

from school.forms import StyledModelForm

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


class AcademicSessionForm(StyledModelForm):
    class Meta:
        model = AcademicSession
        fields = ["name", "start_date", "end_date", "is_current"]
        widgets = {
            "start_date": forms.DateInput(attrs={"type": "date"}),
            "end_date": forms.DateInput(attrs={"type": "date"}),
        }


class ClassRoomForm(StyledModelForm):
    class Meta:
        model = ClassRoom
        fields = ["session", "name", "capacity"]


class SectionForm(StyledModelForm):
    class Meta:
        model = Section
        fields = ["classroom", "name", "class_teacher", "capacity"]


class SubjectForm(StyledModelForm):
    class Meta:
        model = Subject
        fields = ["code", "name", "description", "is_active"]


class SubjectAssignmentForm(StyledModelForm):
    class Meta:
        model = SubjectAssignment
        fields = ["teacher", "section", "subject"]


class RoomForm(StyledModelForm):
    class Meta:
        model = Room
        fields = ["building", "name", "capacity"]


class EnrollmentForm(StyledModelForm):
    class Meta:
        model = Enrollment
        fields = ["student", "section", "enrolled_on", "status"]
        widgets = {"enrolled_on": forms.DateInput(attrs={"type": "date"})}


class ExaminationForm(StyledModelForm):
    class Meta:
        model = Examination
        fields = ["session", "name", "starts_on", "ends_on", "status"]
        widgets = {
            "starts_on": forms.DateInput(attrs={"type": "date"}),
            "ends_on": forms.DateInput(attrs={"type": "date"}),
        }


class ExamScheduleForm(StyledModelForm):
    class Meta:
        model = ExamSchedule
        fields = ["examination", "section", "subject", "room", "scheduled_at", "duration_minutes", "maximum_marks"]
        widgets = {"scheduled_at": forms.DateTimeInput(attrs={"type": "datetime-local"})}


class ResultForm(StyledModelForm):
    class Meta:
        model = Result
        fields = ["exam_schedule", "student", "marks_obtained", "grade", "is_published"]


class TimetableForm(StyledModelForm):
    class Meta:
        model = Timetable
        fields = ["section", "subject", "teacher", "room", "weekday", "starts_at", "ends_at", "is_active"]
        widgets = {
            "starts_at": forms.TimeInput(attrs={"type": "time"}),
            "ends_at": forms.TimeInput(attrs={"type": "time"}),
        }
