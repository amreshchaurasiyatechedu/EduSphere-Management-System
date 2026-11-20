# EduSphere

EduSphere is a Django-based school and college management system for managing student and staff records, role-aware portals, attendance, fees, academics, exams, timetables, notices, and events. It uses Django authentication and ORM-backed workflows, with MySQL 8 as the application database.

## Features

- Role-aware sign-in and dashboards for Super Admin, School Admin, Teacher, Staff, Student, Parent, and Accountant accounts.
- Student and staff registers, parent-child links, attendance, fee payment recording, and protected student, teacher, and staff photo uploads with previews.
- Academic sessions, classes, sections, enrollments, subjects, exams, results, rooms, and conflict-checked timetables.
- Fee categories and structures, student fee assignments, transactional payments, and printable payment reports.
- Notices, events, notifications, leave requests, and administrative activity records.
- Role-linked digital ID cards with random QR verification tokens, expiry/revocation checks, and permission-gated details.
- Responsive light/dark interface, search and pagination, CSV export, PDF reports, and account recovery.

## Technology stack

- Python 3.13 and Django 5.2
- MySQL 8.0 for application data; SQLite for the isolated automated test suite
- HTML5, CSS3, JavaScript ES6+, Bootstrap 5, Bootstrap Icons, and Chart.js
- Pillow for image handling, ReportLab for PDF exports, `qrcode[pil]` for local QR generation, and `python-dotenv` for local environment variables

## Screenshots

No screenshots are checked into the repository yet. Add reviewed application screenshots to `docs/screenshots/` and link them here when available.

## Requirements

- Python 3.13
- Django 5.2
- MySQL 8.0
- Git
- Pillow (profile photo uploads)
- ReportLab (fee ledger and digital ID card PDF exports)
- `qrcode[pil]` (private, server-generated digital ID QR codes)

## Local setup (Windows PowerShell)

1. Install Python 3.13 and MySQL 8.0. Create a local database and application user (recommended instead of using the MySQL root account):

   ```sql
   CREATE DATABASE edusphere_db CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
   CREATE USER 'edusphere'@'localhost' IDENTIFIED BY 'set-a-local-password';
   GRANT ALL PRIVILEGES ON edusphere_db.* TO 'edusphere'@'localhost';
   ```

2. Create and activate a virtual environment, then install dependencies:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   python -m pip install --upgrade pip
   python -m pip install -r requirements.txt
   ```

3. Create your local environment file:

   ```powershell
   Copy-Item .env.example .env
   ```

   Edit `.env` and set `SECRET_KEY`, `DB_USER`, and `DB_PASSWORD`. The database name, host, and port default to `edusphere_db`, `127.0.0.1`, and `3306`. Do not commit `.env` or use development credentials in production.

4. Create tables and an administrator account:

   ```powershell
   python manage.py migrate
   python manage.py createsuperuser
   ```

5. Optionally generate demonstration data as described below, then start the development server:

   ```powershell
   python manage.py runserver
   ```

   Visit `http://127.0.0.1:8000/`. Sign in with the superuser account you created.

## Environment variables

The local template is [.env.example](./.env.example). Settings read:

| Variable | Purpose |
| --- | --- |
| `SECRET_KEY` | Django signing key; required when `DEBUG=False`. |
| `DEBUG` | Enables local development behavior. Keep `False` in production. |
| `ALLOWED_HOSTS` | Comma-separated hostnames allowed to serve the app. |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | MySQL connection settings. |
| `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL` | SMTP settings for password reset delivery. |
| `CSRF_TRUSTED_ORIGINS` | Optional comma-separated trusted HTTPS origins. |
| `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS`, `SECURE_HSTS_INCLUDE_SUBDOMAINS`, `SECURE_HSTS_PRELOAD` | Optional HTTPS/HSTS controls; confirm domain coverage before enabling HSTS subdomains or preload. |
| `PASSWORD_RESET_TIMEOUT` | Password-reset token lifetime in seconds (default: 86400). |
| `LOGIN_THROTTLE_IDENTITY_ATTEMPTS`, `LOGIN_THROTTLE_IP_ATTEMPTS`, `LOGIN_THROTTLE_WINDOW` | Failed-login limits per account identifier and IP, and their rolling window in seconds. |

With `DEBUG=True`, password reset emails use Django's console backend unless `EMAIL_BACKEND` is overridden. Production should use configured SMTP and secure credentials injected through the deployment environment.

## Sample data (local development only)

After migrations, generate a linked demonstration school dataset:

```powershell
python manage.py generate_sample_data
```

The command prompts for a password and confirmation for newly created demo accounts. It refuses to run unless `DEBUG=True`, validates the chosen password with Django's configured validators, does not reset existing account passwords, and is safe to rerun without duplicating generated records. You may pass `--password` for non-interactive local use, but command-line arguments can be retained in shell history.

Generated usernames are `demo.superadmin`, `demo.admin`, `demo.teacher1` through `demo.teacher5`, `demo.student001` through `demo.student020`, and `demo.parent01` through `demo.parent10`. The password is only the value entered for that local run; no default demo password is embedded in the code or created in production.

Use Django Admin at `/django-admin/` for superuser bootstrap and platform-level maintenance. Authorized School Admins and Super Admins manage Student, Teacher, and Staff accounts through **Login accounts** in the application. Available roles are **Super Admin**, **School Admin**, **Teacher**, **Staff**, **Student**, **Parent**, and **Accountant**. Django superusers have global access; ordinary accounts default to the least-privileged Student role. Link student and teacher accounts on their profile records, create Parent profiles and link them to students, and assign teacher grade/section groups in Admin. Teachers without a class assignment see no student records.

Students, teachers, and staff can sign in with their username or institutional email. School Admins and Super Admins manage linked accounts from **Login accounts**. New accounts receive a unique temporary password at their institutional email and must change it before opening any dashboard. Admin credential resets revoke the existing password and send an expiring, single-use password-reset link; passwords are never displayed in the account-management interface. Users can also request a reset from the sign-in page. Configure the `EMAIL_*` settings in `.env` for delivery; development uses Django's console email backend. Account activation is controlled by the Django `is_active` setting.

Institutional email addresses are required and unique, but a domain allowlist is not configured because each deployment's official domain is institution-specific. Account administrators must enter the correct institutional address.

Login failures are throttled per account identifier and source IP (5 and 20 failed attempts respectively within a 15-minute window by default). These limits can be adjusted with `LOGIN_THROTTLE_IDENTITY_ATTEMPTS`, `LOGIN_THROTTLE_IP_ATTEMPTS`, and `LOGIN_THROTTLE_WINDOW`. Reset links expire after 24 hours by default; `PASSWORD_RESET_TIMEOUT` can change this duration in seconds.

Students and parents have a protected `/my-portal/` dashboard. It only returns the signed-in student's profile or the children explicitly linked to a parent account. Role assignments are not editable through profile forms.

## Digital ID cards

All existing account roles can open **My digital ID** from the sidebar or dashboard. Complete, active Student, Teacher, and Staff profiles linked to active accounts receive a card automatically when saved or linked; users can also explicitly generate a card from that page. Incomplete, inactive, or unlinked profiles are not issued active cards. Card details are read from the linked profile, so edits appear on the existing card. A new current academic session issues a new card record while retaining earlier session records. The School Admin role is displayed as Principal, and Super Admin cards use optional contact, designation, and photo fields on the existing User profile; those fields are editable from **My profile** and use the standard validated image upload limits. The username is shown as the Admin ID. Student address is optional and backward-compatible; the card labels the existing guardian phone as guardian contact. Blood group is omitted because it is not collected by the current model.

School Admins and Super Admins can browse and filter accounts by role, class, division, department, and academic year at `/digital-ids/`, issue replacements, revoke cards, and update the institution name, logo, address, contact numbers, email, and signature text at `/digital-ids/settings/`. Card previews flip between front and back; holders can print both sides or download a two-page CR80-sized PDF from `/digital-id/download.pdf`. Administrators can download another user's card from that user's card page. Card validity is set to the current academic session's end date. A new card record preserves prior revoked cards and uses a cryptographically random token in its QR URL; personal data and database IDs are not encoded in the QR code.

Public verification is available at `/id/verify/<token>/`. It reports valid, invalid, expired, deactivated, and revoked states, and is rate-limited per client IP using `DIGITAL_ID_VERIFY_MAX_REQUESTS` and `DIGITAL_ID_VERIFY_WINDOW` (60 requests per 60 seconds by default). Valid public student checks show only the student's photo, name, admission number, class/section, academic year, institution, and validity. School Admins, Super Admins, and users assigned the Django permission `school.view_digital_id_sensitive_details` can expand additional details. Verification pages and photo responses are non-cacheable; the random token is a bearer credential, so cards should be handled as confidential identity documents.

Apply pending additive migrations with the normal deployment step, `python manage.py migrate`. They add the optional Student address and Admin/Principal profile fields plus the institution/card tables without rewriting existing profile records. Install the QR dependency with `python -m pip install -r requirements.txt`.

The interface includes a persistent light/dark theme, collapsible desktop navigation, searchable student selectors, Chart.js dashboard analytics, image uploads (5 MB maximum), toast feedback, a sign-out confirmation dialog, and PDF exports for the filtered fee ledger and digital ID cards. Bootstrap 5, Bootstrap Icons, Chart.js, and Inter are loaded from their public CDNs, so the interface needs internet access to load those assets.

## Roles and access

- **Super Admin:** global system access.
- **School Admin:** school records and institutional operations.
- **Teacher:** assigned student groups and academic workflows.
- **Staff:** their own linked employee record and staff workspace.
- **Student:** their own linked student record and portal.
- **Parent:** only explicitly linked children and their portal.
- **Accountant:** fee structures, student fee assignments, and recorded payments.

## Project architecture

The established `school` app contains the custom user, student and staff records, attendance, and the original portal workflows. New domains are separated into Django apps under `apps/`:

- `school/views/`: dashboard and portal, student, staff, attendance, fee, and profile views are separated by workflow.
- `apps.academics`: sessions, classes, sections, enrollments, subjects, exams, results, rooms, and timetables.
- `apps.finance`: fee categories, class/session fee structures, student fee assignments, and a `Payment` proxy over the existing payment table.
- `apps.communication`: notices, events, and user notifications.
- `apps.operations`: leave applications and append-only activity records.
- `edusphere`: project settings and URL/ASGI/WSGI configuration.

Each domain app owns its models, admin registration, and tests; transactional operations such as fee posting and timetable allocation live in `services.py`. The apps can add forms, URLs, views, and service tests as their user workflows are delivered.

`school.Staff` and `finance.Payment` are proxy models over the existing `school.Employee` and `school.FeePayment` tables. This preserves current records and APIs without introducing duplicate staff or payment storage.

## Database relationships

The following ER diagram documents the core foreign-key and many-to-many-through relationships. `Payment` is a proxy for the existing `school.FeePayment` table, so it does not create a second payment ledger.

```mermaid
erDiagram
    USER ||--o| STUDENT : account
    USER ||--o| EMPLOYEE : account
    USER ||--o| PARENT : account
    EMPLOYEE }o--o| DEPARTMENT : belongs_to
    EMPLOYEE ||--o| TEACHER : profile
    PARENT ||--o{ PARENT_STUDENT : links
    STUDENT ||--o{ PARENT_STUDENT : linked_to
    ACADEMIC_SESSION ||--o{ CLASSROOM : contains
    CLASSROOM ||--o{ SECTION : contains
    STUDENT ||--o{ ENROLLMENT : enrolls
    SECTION ||--o{ ENROLLMENT : includes
    TEACHER ||--o{ SUBJECT_ASSIGNMENT : teaches
    SECTION ||--o{ SUBJECT_ASSIGNMENT : offers
    SUBJECT ||--o{ SUBJECT_ASSIGNMENT : assigned
    STUDENT ||--o{ ATTENDANCE : records
    ACADEMIC_SESSION ||--o{ FEE_STRUCTURE : configures
    CLASSROOM ||--o{ FEE_STRUCTURE : priced_for
    FEE_CATEGORY ||--o{ FEE_STRUCTURE : categorizes
    STUDENT ||--o{ STUDENT_FEE : charged
    FEE_STRUCTURE ||--o{ STUDENT_FEE : assigns
    STUDENT ||--o{ PAYMENT : pays
    STUDENT_FEE o|--o{ PAYMENT : settles
    ACADEMIC_SESSION ||--o{ EXAMINATION : schedules
    EXAMINATION ||--o{ EXAM_SCHEDULE : contains
    SECTION ||--o{ EXAM_SCHEDULE : takes
    SUBJECT ||--o{ EXAM_SCHEDULE : tests
    EXAM_SCHEDULE ||--o{ RESULT : produces
    STUDENT ||--o{ RESULT : receives
    SECTION ||--o{ TIMETABLE : scheduled
    SUBJECT ||--o{ TIMETABLE : taught
    TEACHER ||--o{ TIMETABLE : assigned
    ROOM ||--o{ TIMETABLE : hosts
    SECTION o|--o{ NOTICE : targets
    USER ||--o{ NOTIFICATION : receives
    NOTICE o|--o{ NOTIFICATION : triggers
    EVENT o|--o{ NOTIFICATION : triggers
    EMPLOYEE ||--o{ LEAVE_APPLICATION : requests
    USER o|--o{ ACTIVITY_LOG : performs
```

Database uniqueness and check constraints protect duplicate session/class/section/enrollment/subject assignments, fee structures and payments, exam results, and invalid dates, marks, amounts, capacities, and timetable periods. `Enrollment` is the canonical class allocation for the new academic workflows. Class-teacher and subject assignments scope teachers to actively enrolled students. The original student register still has its grade/section text fields for compatibility with the current forms; those fields and the older grade-based teacher assignment are transitional and should be removed when the register UI is switched to session/section enrollment.

Monetary values use `DecimalField`. Student fee balances are derived from the assigned structure and recorded payments; `apps.finance.services.record_payment()` locks the fee assignment in a transaction and rejects overpayments. Timetable overlap checks are performed by `apps.academics.services.save_timetable_entry()`, which locks the affected section, teacher, and room before validation and save.

## Validation

Run Django checks against the configured database. The MySQL server must be available:

```powershell
python manage.py check
```

The automated workflow and domain-model tests use SQLite and do not require a running MySQL service:

```powershell
python manage.py test --settings=edusphere.test_settings
```

Check that committed migrations match the models:

```powershell
python manage.py makemigrations --check --dry-run
```

Production database migration steps:

```powershell
python manage.py migrate
python manage.py check --deploy
```

The application itself is configured to use MySQL via `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, and `DB_PORT`. Automated test success on SQLite does not replace validating schema migrations against the target MySQL 8 deployment.

Uploaded student, teacher, and staff photos use random, non-identifying names under `MEDIA_ROOT` (`media/` by default) and are returned by permission-checked endpoints. Staff and teacher profile pages reuse the shared photo-preview modal. Do not expose `MEDIA_ROOT` as a public web directory or bucket. For production, set `DEBUG=False`, configure HTTPS/HSTS, and provide `SECRET_KEY`, `ALLOWED_HOSTS`, trusted CSRF origins when needed, and secure database credentials through the environment.

## Security

- Passwords use Django's password hashing and configured validators. CSRF protection, backend role checks, and object-level access restrictions protect authenticated workflows.
- Mandatory first-use password changes, one-time reset links, and database-backed login throttling protect account credentials. Authentication successes, failures, password changes, and administrator resets are written to the activity log without recording passwords.
- Set a unique secret key and database credentials through environment variables; never commit secrets.
- The sample-data command is disabled when `DEBUG=False`; it has no built-in production credentials.
- Keep dependencies current, serve only over HTTPS, configure production email and trusted hosts/origins, and run `check --deploy` before deployment.
- Student images are validated and served only through an authorized application endpoint. Keep media storage private and back it up according to institutional policy.

## Future improvements

- Future student-facing modules (such as library or transport) should reference the existing `school.Student` record with a foreign key instead of creating duplicate student identities or copying profile data.
- Complete remaining CRUD pages and parent/student timetable, result, and fee views.
- Expand the automated suite and validate migrations against a provisioned MySQL 8 instance.
- Add institution-level tenancy, configurable grading/fee policies, and production-grade observability and backup procedures.
- Replace public-CDN assets with self-hosted or institution-approved asset delivery where required.
