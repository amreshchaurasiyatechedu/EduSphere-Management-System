from django.db.models import Q

from .models import ParentStudent, Student, TeacherGroupAssignment, User


def is_super_admin(user):
    return user.is_authenticated and (user.is_superuser or user.role == User.Role.SUPER_ADMIN)


def is_school_admin(user):
    return user.is_authenticated and (is_super_admin(user) or user.role == User.Role.SCHOOL_ADMIN)


def accessible_students(user):
    if not user.is_authenticated:
        return Student.objects.none()
    if is_school_admin(user):
        return Student.objects.all()
    if user.role == User.Role.STUDENT:
        return Student.objects.filter(user=user)
    if user.role == User.Role.PARENT:
        linked_ids = ParentStudent.objects.filter(parent__user=user).values("student_id")
        return Student.objects.filter(pk__in=linked_ids)
    if user.role == User.Role.TEACHER:
        scope = Q(pk__in=[])
        for assignment in TeacherGroupAssignment.objects.filter(teacher=user).only("grade", "section"):
            group = Q(grade=assignment.grade)
            if assignment.section:
                group &= Q(section=assignment.section)
            scope |= group
        academic_scope = Q(
            enrollments__status="enrolled",
        ) & (
            Q(enrollments__section__class_teacher__staff__user=user)
            | Q(enrollments__section__subject_assignments__teacher__staff__user=user)
        )
        return Student.objects.filter(scope | academic_scope).distinct()
    return Student.objects.none()
