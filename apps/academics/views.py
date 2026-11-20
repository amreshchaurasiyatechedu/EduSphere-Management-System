from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db import IntegrityError
from django.db.models import Q
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render

from school.decorators import roles_required
from school.models import User
from school.view_helpers import page_for_request

from .forms import (
    AcademicSessionForm,
    ClassRoomForm,
    EnrollmentForm,
    ExaminationForm,
    SectionForm,
    SubjectForm,
    TimetableForm,
)
from .models import AcademicSession, ClassRoom, Enrollment, Examination, Section, Subject, Timetable
from .services import save_timetable_entry


@roles_required(User.Role.SCHOOL_ADMIN)
def academics_index(request):
    return redirect("academics:session_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def session_list(request):
    objects = AcademicSession.objects.all()
    return _resource_list(
        request,
        objects,
        title="Academic sessions",
        add_url="academics:session_create",
        edit_url="academics:session_edit",
        delete_url="academics:session_delete",
        columns=["Name", "Dates", "Current"],
        row_values=lambda obj: [obj.name, f"{obj.start_date:%d %b %Y} – {obj.end_date:%d %b %Y}", "Yes" if obj.is_current else "No"],
    )


@roles_required(User.Role.SCHOOL_ADMIN)
def session_create(request):
    return _resource_create(request, AcademicSessionForm, "Add academic session", "academics:session_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def session_edit(request, pk):
    return _resource_edit(request, pk, AcademicSession, AcademicSessionForm, "Edit academic session", "academics:session_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def session_delete(request, pk):
    return _resource_delete(request, pk, AcademicSession, "academic session", "academics:session_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def classroom_list(request):
    objects = ClassRoom.objects.select_related("session").all()
    return _resource_list(
        request,
        objects,
        title="Classes",
        add_url="academics:classroom_create",
        edit_url="academics:classroom_edit",
        delete_url="academics:classroom_delete",
        columns=["Class", "Session", "Capacity"],
        row_values=lambda obj: [obj.name, str(obj.session), obj.capacity or "Not set"],
    )


@roles_required(User.Role.SCHOOL_ADMIN)
def classroom_create(request):
    return _resource_create(request, ClassRoomForm, "Add class", "academics:classroom_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def classroom_edit(request, pk):
    return _resource_edit(request, pk, ClassRoom, ClassRoomForm, "Edit class", "academics:classroom_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def classroom_delete(request, pk):
    return _resource_delete(request, pk, ClassRoom, "class", "academics:classroom_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def subject_list(request):
    objects = Subject.objects.all()
    return _resource_list(
        request,
        objects,
        title="Subjects",
        add_url="academics:subject_create",
        edit_url="academics:subject_edit",
        delete_url="academics:subject_delete",
        columns=["Code", "Subject", "Status"],
        row_values=lambda obj: [obj.code, obj.name, "Active" if obj.is_active else "Inactive"],
    )


@roles_required(User.Role.SCHOOL_ADMIN)
def subject_create(request):
    return _resource_create(request, SubjectForm, "Add subject", "academics:subject_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def subject_edit(request, pk):
    return _resource_edit(request, pk, Subject, SubjectForm, "Edit subject", "academics:subject_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def subject_delete(request, pk):
    return _resource_delete(request, pk, Subject, "subject", "academics:subject_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def section_list(request):
    objects = Section.objects.select_related("classroom", "classroom__session", "class_teacher").all()
    return _resource_list(
        request,
        objects,
        title="Class sections",
        add_url="academics:section_create",
        edit_url="academics:section_edit",
        delete_url="academics:section_delete",
        columns=["Section", "Class", "Class teacher", "Capacity"],
        row_values=lambda obj: [obj.name, str(obj.classroom), str(obj.class_teacher) if obj.class_teacher else "Not assigned", obj.capacity or "Not set"],
    )


@roles_required(User.Role.SCHOOL_ADMIN)
def section_create(request):
    return _resource_create(request, SectionForm, "Add class section", "academics:section_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def section_edit(request, pk):
    return _resource_edit(request, pk, Section, SectionForm, "Edit class section", "academics:section_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def section_delete(request, pk):
    return _resource_delete(request, pk, Section, "class section", "academics:section_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def enrollment_list(request):
    objects = Enrollment.objects.select_related("student", "section", "section__classroom", "section__classroom__session").all()
    return _resource_list(
        request,
        objects,
        title="Student enrollments",
        add_url="academics:enrollment_create",
        edit_url="academics:enrollment_edit",
        delete_url="academics:enrollment_delete",
        columns=["Student", "Section", "Enrolled", "Status"],
        row_values=lambda obj: [str(obj.student), str(obj.section), obj.enrolled_on.strftime("%d %b %Y"), obj.get_status_display()],
    )


@roles_required(User.Role.SCHOOL_ADMIN)
def enrollment_create(request):
    return _resource_create(request, EnrollmentForm, "Add enrollment", "academics:enrollment_list", use_service=enroll_student)


@roles_required(User.Role.SCHOOL_ADMIN)
def enrollment_edit(request, pk):
    return _resource_edit(request, pk, Enrollment, EnrollmentForm, "Edit enrollment", "academics:enrollment_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def enrollment_delete(request, pk):
    return _resource_delete(request, pk, Enrollment, "student enrollment", "academics:enrollment_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def examination_list(request):
    objects = Examination.objects.select_related("session").all()
    return _resource_list(
        request,
        objects,
        title="Examinations",
        add_url="academics:examination_create",
        edit_url="academics:examination_edit",
        delete_url="academics:examination_delete",
        columns=["Examination", "Session", "Dates", "Status"],
        row_values=lambda obj: [obj.name, str(obj.session), f"{obj.starts_on:%d %b} – {obj.ends_on:%d %b %Y}", obj.get_status_display()],
    )


@roles_required(User.Role.SCHOOL_ADMIN)
def examination_create(request):
    return _resource_create(request, ExaminationForm, "Add examination", "academics:examination_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def examination_edit(request, pk):
    return _resource_edit(request, pk, Examination, ExaminationForm, "Edit examination", "academics:examination_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def examination_delete(request, pk):
    return _resource_delete(request, pk, Examination, "examination", "academics:examination_list")


@roles_required(User.Role.SCHOOL_ADMIN)
def timetable_list(request):
    objects = Timetable.objects.select_related("section", "section__classroom", "subject", "teacher", "room").all()
    return _resource_list(
        request,
        objects,
        title="Timetable",
        add_url="academics:timetable_create",
        edit_url="academics:timetable_edit",
        delete_url="academics:timetable_delete",
        columns=["Day", "Period", "Section", "Subject", "Teacher", "Room"],
        row_values=lambda obj: [obj.get_weekday_display(), f"{obj.starts_at:%H:%M} – {obj.ends_at:%H:%M}", str(obj.section), str(obj.subject), str(obj.teacher), str(obj.room)],
    )


@roles_required(User.Role.SCHOOL_ADMIN)
def timetable_create(request):
    return _resource_create(request, TimetableForm, "Add timetable period", "academics:timetable_list", use_timetable_service=True)


@roles_required(User.Role.SCHOOL_ADMIN)
def timetable_edit(request, pk):
    return _resource_edit(request, pk, Timetable, TimetableForm, "Edit timetable period", "academics:timetable_list", use_timetable_service=True)


@roles_required(User.Role.SCHOOL_ADMIN)
def timetable_delete(request, pk):
    return _resource_delete(request, pk, Timetable, "timetable period", "academics:timetable_list")


def _resource_list(request, objects, *, title, add_url, edit_url, delete_url, columns, row_values):
    query = request.GET.get("q", "").strip()
    if query:
        search = Q()
        model_field_names = {field.name for field in objects.model._meta.get_fields()}
        for field_name in ("name", "code", "title"):
            if field_name in model_field_names:
                search |= Q(**{f"{field_name}__icontains": query})
        if search.children:
            objects = objects.filter(search)
    page_obj = page_for_request(request, objects)
    rows = [{"pk": obj.pk, "values": row_values(obj)} for obj in page_obj]
    return render(
        request,
        "apps/resource_list.html",
        {
            "title": title,
            "query": query,
            "columns": columns,
            "rows": rows,
            "page_obj": page_obj,
            "add_url": add_url,
            "edit_url": edit_url,
            "delete_url": delete_url,
        },
    )


def _resource_create(request, form_class, title, redirect_name, *, use_service=None, use_timetable_service=False):
    form = form_class(request.POST or None)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                if use_timetable_service:
                    save_timetable_entry(form.save(commit=False))
                elif use_service:
                    use_service(
                        student_id=form.cleaned_data["student"].pk,
                        section_id=form.cleaned_data["section"].pk,
                        enrolled_on=form.cleaned_data["enrolled_on"],
                        status=form.cleaned_data["status"],
                    )
                else:
                    form.save()
        except (ValidationError, IntegrityError) as error:
            if isinstance(error, ValidationError):
                form.add_error(None, error)
            else:
                form.add_error(None, "This record conflicts with an existing academic record.")
        else:
            messages.success(request, f"{title} was saved.")
            return redirect(redirect_name)
    return render(request, "school/form.html", {"form": form, "title": title, "eyebrow": "Academic administration", "cancel_url": redirect_name})


def _resource_edit(request, pk, model, form_class, title, redirect_name, *, use_timetable_service=False):
    instance = get_object_or_404(model, pk=pk)
    form = form_class(request.POST or None, instance=instance)
    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                if use_timetable_service:
                    save_timetable_entry(form.save(commit=False))
                else:
                    form.save()
        except (ValidationError, IntegrityError) as error:
            if isinstance(error, ValidationError):
                form.add_error(None, error)
            else:
                form.add_error(None, "This record conflicts with an existing academic record.")
        else:
            messages.success(request, f"{title} was saved.")
            return redirect(redirect_name)
    return render(request, "school/form.html", {"form": form, "title": title, "eyebrow": "Academic administration", "cancel_url": redirect_name})


def _resource_delete(request, pk, model, object_type, redirect_name):
    instance = get_object_or_404(model, pk=pk)
    if request.method == "POST":
        try:
            with transaction.atomic():
                instance.delete()
        except ProtectedError:
            messages.error(request, f"This {object_type} is linked to other records and cannot be deleted.")
            return redirect(redirect_name)
        messages.success(request, f"The {object_type} was deleted.")
        return redirect(redirect_name)
    return render(
        request,
        "school/confirm_delete.html",
        {
            "object": instance,
            "object_type": object_type,
            "cancel_url": redirect_name,
        },
    )


def enroll_student(**kwargs):
    from .services import enroll_student as service

    return service(**kwargs)
