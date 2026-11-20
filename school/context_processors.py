from .models import User
from .access import is_super_admin


def navigation_context(request):
    if not request.user.is_authenticated:
        return {"navigation_items": []}

    role = request.user.role
    is_admin = request.user.is_superuser or role in {User.Role.SUPER_ADMIN, User.Role.SCHOOL_ADMIN}
    is_super_admin_user = is_super_admin(request.user)
    items = [
        {"label": "Overview", "url": "dashboard", "icon": "grid", "roles": None},
        {"label": "My digital ID", "url": "digital_id_card", "icon": "staff", "roles": None},
        {"label": "Digital IDs", "url": "digital_id_list", "icon": "staff", "roles": {User.Role.SUPER_ADMIN}, "super_admin_only": True},
        {"label": "ID card settings", "url": "digital_id_settings", "icon": "staff", "roles": {User.Role.SUPER_ADMIN, User.Role.SCHOOL_ADMIN}},
        {"label": "Students", "url": "students", "icon": "students", "roles": {User.Role.SUPER_ADMIN, User.Role.SCHOOL_ADMIN, User.Role.TEACHER}},
        {"label": "Staff", "url": "staff", "icon": "staff", "roles": {User.Role.SUPER_ADMIN, User.Role.SCHOOL_ADMIN}},
        {"label": "Teachers", "url": "teachers", "icon": "staff", "roles": {User.Role.SUPER_ADMIN, User.Role.SCHOOL_ADMIN}},
        {"label": "Login accounts", "url": "account_list", "icon": "staff", "roles": {User.Role.SUPER_ADMIN, User.Role.SCHOOL_ADMIN}},
        {"label": "Attendance", "url": "attendance", "icon": "attendance", "roles": {User.Role.SUPER_ADMIN, User.Role.SCHOOL_ADMIN, User.Role.TEACHER}},
        {"label": "Academics", "url": "academics:index", "icon": "calendar", "roles": {User.Role.SUPER_ADMIN, User.Role.SCHOOL_ADMIN}},
        {"label": "Fee collection", "url": "fees", "icon": "fees", "roles": {User.Role.SUPER_ADMIN, User.Role.SCHOOL_ADMIN, User.Role.ACCOUNTANT}},
        {"label": "Fee setup", "url": "finance:index", "icon": "fees", "roles": {User.Role.SUPER_ADMIN, User.Role.SCHOOL_ADMIN, User.Role.ACCOUNTANT}},
        {"label": "Communication", "url": "communication:index", "icon": "calendar", "roles": {User.Role.SUPER_ADMIN, User.Role.SCHOOL_ADMIN}},
        {"label": "Leave applications", "url": "operations:leave_list", "icon": "attendance", "roles": {User.Role.SUPER_ADMIN, User.Role.SCHOOL_ADMIN}},
        {"label": "My portal", "url": "my_portal", "icon": "students", "roles": {User.Role.STUDENT, User.Role.PARENT}},
        {"label": "My profile", "url": "profile", "icon": "staff", "roles": None},
        {"label": "Password & security", "url": "password_change", "icon": "staff", "roles": None},
    ]
    return {
        "navigation_items": [
            item
            for item in items
            if (item["url"] != "my_portal" or not is_admin)
            and (not item.get("super_admin_only") or is_super_admin_user)
            and (item["roles"] is None or role in item["roles"] or is_admin)
        ],
        "role_label": request.user.role_label,
    }
