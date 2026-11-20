from django.db import transaction

from school.models import Student, Teacher

from .models import Enrollment, Room, Section, Timetable


@transaction.atomic
def enroll_student(*, student_id, section_id, enrolled_on, status=Enrollment.Status.ENROLLED):
    student = Student.objects.select_for_update().get(pk=student_id)
    section = Section.objects.select_related("classroom__session").get(pk=section_id)
    enrollment = Enrollment(student=student, section=section, enrolled_on=enrolled_on, status=status)
    enrollment.full_clean()
    enrollment.save()
    return enrollment


@transaction.atomic
def save_timetable_entry(entry):
    if entry.section_id:
        Section.objects.select_for_update().get(pk=entry.section_id)
    if entry.teacher_id:
        Teacher.objects.select_for_update().get(pk=entry.teacher_id)
    if entry.room_id:
        Room.objects.select_for_update().get(pk=entry.room_id)
    entry.full_clean()
    entry.save()
    return entry
