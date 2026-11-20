# EduSphere Security Review

Review date: 2026-11-20

## Scope

The review covered authentication, role and object authorization, CSRF, session cookies,
production security settings, file uploads, raw SQL usage, sensitive templates, the parent
and student portals, and the academic, fee, communication, and operations routes.

## Summary

No high-confidence exploitable vulnerability was identified in the reviewed application
paths. Django ORM queries and model constraints are used instead of raw SQL. Role-protected
views reject unauthorized roles, object detail views use `accessible_students()`, and
student photo delivery is permission-checked.

## Authentication and sessions

- Passwords use Django's configured hashing and validation framework.
- Inactive accounts are rejected by Django authentication.
- Session age is capped at eight hours.
- Session and CSRF cookies are HTTP-only, SameSite Lax, and HTTPS-only outside DEBUG mode.
- Logout requires POST and CSRF protection.
- Password reset and password change use Django authentication views.
- Production redirects HTTP, applies HSTS, disables frame embedding, and sets secure
  content/referrer/cross-origin headers.

## Authorization

- Administration routes use `roles_required` and school administrator or super-admin
  authorization as appropriate.
- Student lists use `accessible_students()` for administrator, teacher, student, and parent roles.
- Student detail and photo endpoints both resolve through `accessible_students()`.
- Parent access requires an explicit `ParentStudent` link.
- Student access requires the account linked in `Student.user`.
- Teacher access requires explicit legacy group assignments or normalized section
  class-teacher/subject-assignment relationships.
- Accountant and finance routes do not expose the student register unless explicitly allowed.

## CSRF and state changes

- State-changing Django views rely on CSRF middleware.
- Logout uses POST.
- Student deletion requires POST and confirmation.
- Delete, fee, attendance, academic, communication, fee setup, and leave workflows reject
  unauthorized users before processing form state.

## Uploads

- Student photos are limited to 5 MB and 5000 pixels per dimension.
- Upload format is verified by Pillow, then checked against the filename extension.
- Upload names use UUID-based paths under `students/`.
- Media access is private, non-cacheable, no-store, and `nosniff`.
- The application does not expose student photos through public static/media URL serving in
  production; the permission-checked endpoint must remain backed by private storage.

## SQL and data exposure

- No raw SQL, cursor execution, or dynamic SQL was found in the application code.
- Search and filter parameters are passed through Django ORM lookups.
- Templates and Django autoescaping prevent HTML/JavaScript injection.
- Password-reset email and Django form help-text `safe` filters contain framework-generated
  text rather than untrusted database values.

## Production recommendations

1. Run MySQL 8 migration and integration checks against the target server.
2. Set `DEBUG=False`, a unique `SECRET_KEY`, explicit `ALLOWED_HOSTS`, and trusted origins.
3. Store media in private storage and use signed or permission-checked delivery.
4. Consider adding a Content Security Policy after host and CDN requirements are finalized.
5. Add `SECURE_HSTS_INCLUDE_SUBDOMAINS=True` and preload only after all subdomains are HTTPS-only.

## Verification

Run:

```powershell
python manage.py test --settings=edusphere.test_settings
python manage.py check --settings=edusphere.test_settings
python manage.py makemigrations --check --dry-run --settings=edusphere.test_settings
```
