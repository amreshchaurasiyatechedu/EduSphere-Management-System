import base64
from datetime import date
from io import BytesIO

import qrcode
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from apps.academics.models import AcademicSession, Enrollment

from .models import DigitalIDCard, Employee, Parent, Student, Teacher, User


ADMIN_CARD_ROLE = "admin"


def _role_for_user(user):
    if user.is_superuser or user.role == User.Role.SUPER_ADMIN:
        return User.Role.SUPER_ADMIN
    if user.role == User.Role.SCHOOL_ADMIN:
        return User.Role.SCHOOL_ADMIN
    if user.is_staff:
        return ADMIN_CARD_ROLE
    return user.role


def role_label_for_user(user):
    role = _role_for_user(user)
    if role == ADMIN_CARD_ROLE:
        return "Admin"
    return {
        User.Role.SCHOOL_ADMIN: "Principal",
        User.Role.SUPER_ADMIN: "Super Admin",
    }.get(role, user.get_role_display())


def _has_required_text(profile, fields):
    return all(bool((getattr(profile, field, "") or "").strip()) for field in fields)


def _student_has_required_information(student):
    return _has_required_text(
        student,
        ("admission_number", "first_name", "last_name", "grade", "guardian_name", "guardian_phone"),
    )


def _employee_has_required_information(employee):
    return _has_required_text(
        employee,
        ("employee_id", "first_name", "last_name", "designation"),
    )


def _active_profile(user):
    role = _role_for_user(user)
    if role == User.Role.STUDENT:
        student = Student.objects.filter(user=user).first()
        return bool(
            student
            and student.status == Student.Status.ENROLLED
            and _student_has_required_information(student)
        )
    if role == User.Role.TEACHER:
        employee = Employee.objects.filter(user=user).first()
        return bool(
            employee
            and employee.is_active
            and _employee_has_required_information(employee)
            and Teacher.objects.filter(staff=employee).exists()
        )
    if role == User.Role.STAFF:
        employee = Employee.objects.filter(user=user).first()
        return bool(
            employee
            and employee.is_active
            and _employee_has_required_information(employee)
        )
    return True


@transaction.atomic
def ensure_digital_id_for_profile(profile, issued_by=None):
    if isinstance(profile, Student):
        user_id = profile.user_id
    elif isinstance(profile, Teacher):
        user_id = profile.staff.user_id
    elif isinstance(profile, Employee):
        user_id = profile.user_id
    else:
        raise TypeError("Digital IDs can only be ensured for Student, Teacher, or Employee profiles.")

    if not user_id:
        return None, False, "unlinked"

    user = User.objects.get(pk=user_id)
    if not user.is_active or not _active_profile(user):
        return None, False, "inactive_or_incomplete"

    today = timezone.localdate()
    session = AcademicSession.objects.filter(is_current=True).first()
    if session is None or session.end_date < today:
        return None, False, "session_unavailable"

    card, created = get_or_issue_digital_id(user, issued_by=issued_by)
    return card, created, ""


@transaction.atomic
def get_or_issue_digital_id(user, issued_by=None):
    user = User.objects.select_for_update().get(pk=user.pk)
    if not user.is_active or not _active_profile(user):
        raise ValidationError("A digital ID can only be issued to an active account and profile.")

    today = timezone.localdate()
    session = AcademicSession.objects.filter(is_current=True).first()
    if session is None or session.end_date < today:
        raise ValidationError("Set a non-expired current academic session before issuing digital IDs.")

    existing = (
        DigitalIDCard.objects.filter(user=user, session=session, revoked_at__isnull=True)
        .order_by("-issued_at")
        .first()
    )
    if existing and existing.valid_until >= today:
        if not existing.identity_snapshot:
            existing.identity_snapshot = identity_snapshot_for_card(existing)
            existing.save(update_fields=["identity_snapshot"])
        return existing, False

    card = DigitalIDCard(
        user=user,
        session=session,
        valid_until=session.end_date,
        issued_by=issued_by,
    )
    card.identity_snapshot = identity_snapshot_for_card(card)
    card.save()
    return card, True


def digital_id_status(card, today=None):
    today = today or timezone.localdate()
    if card.revoked_at:
        return "revoked", "Revoked"
    if not card.user.is_active or not _active_profile(card.user):
        return "deactivated", "Deactivated account"
    if card.valid_until < today:
        return "expired", "Expired"
    return "valid", "Valid"


def _live_identity_for_card(card):
    user = card.user
    role = _role_for_user(user)
    student = Student.objects.filter(user=user).first() if role == User.Role.STUDENT else None
    employee = (
        Employee.objects.filter(user=user).select_related("department").first()
        if role in {User.Role.TEACHER, User.Role.STAFF}
        else None
    )
    parent = Parent.objects.filter(user=user).first() if role == User.Role.PARENT else None
    teacher = Teacher.objects.filter(staff=employee).first() if employee else None

    role_label = role_label_for_user(user)
    identity = {
        "name": user.get_full_name() or user.username,
        "role": role_label,
        "identifier": "",
        "identifier_label": "",
        "subtitle": role_label,
        "photo": None,
        "photo_source": None,
        "group": "",
        "group_label": "",
        "academic_year": card.session.name,
        "date_of_birth": None,
        "email": user.email,
        "phone": "",
        "address": "",
        "qualification": "",
    }

    if student:
        enrollment = (
            Enrollment.objects.filter(
                student=student,
                section__classroom__session=card.session,
                status=Enrollment.Status.ENROLLED,
            )
            .select_related("section__classroom")
            .first()
        )
        identity.update(
            {
                "name": student.full_name,
                "identifier": student.admission_number,
                "identifier_label": "Admission no.",
                "subtitle": "Student",
                "photo": student.photo or None,
                "photo_source": "student.photo" if student.photo else None,
                "group": (
                    f"{enrollment.section.classroom.name} · Section {enrollment.section.name}"
                    if enrollment
                    else f"{student.grade} · Section {student.section}" if student.section else student.grade
                ),
                "group_label": "Class / section",
                "academic_year": card.session.name,
                "date_of_birth": student.date_of_birth,
                "email": student.email or user.email,
                "phone": student.guardian_phone,
                "address": student.address,
            }
        )
    elif employee:
        employee_photo = employee.photo
        if teacher and teacher.photo:
            employee_photo = teacher.photo
        photo_source = (
            "teacher.photo"
            if teacher and teacher.photo
            else "employee.photo"
            if employee.photo
            else None
        )
        identity.update(
            {
                "name": f"{employee.first_name} {employee.last_name}",
                "identifier": employee.employee_id,
                "identifier_label": "Employee ID",
                "subtitle": employee.designation,
                "photo": employee_photo or None,
                "photo_source": photo_source,
                "group": employee.department.name if employee.department else "",
                "group_label": "Department",
                "email": employee.email or user.email,
                "phone": employee.phone,
                "academic_year": card.session.name if teacher else "",
                "qualification": teacher.qualification if teacher else "",
            }
        )
    elif role in {ADMIN_CARD_ROLE, User.Role.SCHOOL_ADMIN, User.Role.SUPER_ADMIN}:
        identity.update(
            {
                "role": role_label,
                "identifier": user.username,
                "identifier_label": "Admin ID",
                "subtitle": user.designation
                or ("Principal" if role == User.Role.SCHOOL_ADMIN else "Administrator"),
                "photo": user.profile_photo or None,
                "photo_source": "user.profile_photo" if user.profile_photo else None,
                "email": user.email,
                "phone": user.phone,
            }
        )
    elif parent:
        identity.update({"phone": parent.phone, "address": parent.address})

    return identity


def identity_snapshot_for_card(card):
    identity = _live_identity_for_card(card)
    return {
        key: (
            value.name
            if key == "photo" and value
            else value.isoformat()
            if key == "date_of_birth" and value
            else value
        )
        for key, value in identity.items()
    }


def update_digital_id_identity(card):
    new_snapshot = identity_snapshot_for_card(card)
    old_snapshot = card.identity_snapshot or {}
    changed_fields = sorted(
        key
        for key in new_snapshot
        if old_snapshot.get(key) != new_snapshot[key]
    )
    if changed_fields:
        card.identity_snapshot = new_snapshot
        card.save(update_fields=["identity_snapshot"])
    return changed_fields


def identity_for_card(card):
    snapshot = card.identity_snapshot
    if not snapshot:
        return _live_identity_for_card(card)

    identity = dict(snapshot)
    date_of_birth = identity.get("date_of_birth")
    if date_of_birth:
        identity["date_of_birth"] = date.fromisoformat(date_of_birth)
    photo_name = identity.get("photo")
    photo_source = identity.pop("photo_source", None)
    if photo_name:
        role = _role_for_user(card.user)
        if photo_source == "student.photo" or (
            photo_source is None and role == User.Role.STUDENT
        ):
            model, field_name, relation = Student, "photo", {"user": card.user}
        elif photo_source == "teacher.photo":
            model, field_name, relation = Teacher, "photo", {"staff__user": card.user}
        elif photo_source == "employee.photo" or (
            photo_source is None and role in {User.Role.TEACHER, User.Role.STAFF}
        ):
            model, field_name, relation = Employee, "photo", {"user": card.user}
        else:
            model, field_name, relation = User, "profile_photo", {"pk": card.user_id}
        owner = model.objects.filter(**relation).first() or card.user
        field = model._meta.get_field(field_name)
        identity["photo"] = field.attr_class(owner, field, photo_name)
    else:
        identity["photo"] = None
    return identity


def profile_photo_for_card(card):
    return identity_for_card(card)["photo"]


def qr_code_data_uri(verification_url):
    code = qrcode.QRCode(
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=7,
        border=2,
    )
    code.add_data(verification_url)
    code.make(fit=True)
    image = code.make_image(fill_color="#1A120E", back_color="#FFFFFF")
    output = BytesIO()
    image.save(output, format="PNG")
    return f"data:image/png;base64,{base64.b64encode(output.getvalue()).decode('ascii')}"
