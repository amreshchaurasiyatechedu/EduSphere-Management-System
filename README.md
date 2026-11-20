# EduSphere

**School and college operations, organized around one connected student record.**

EduSphere is a Django application for managing core school and college records and workflows: student and employee profiles, attendance, academic setup, fee collection, communications, and digital identity cards. It uses Django's ORM and authentication system with MySQL as its configured application database.

[![Python](https://img.shields.io/badge/Python-Django%20runtime-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![Django](https://img.shields.io/badge/Django-5.2-092E20?logo=django&logoColor=white)](https://www.djangoproject.com/)
[![MySQL](https://img.shields.io/badge/Database-MySQL%208.0-4479A1?logo=mysql&logoColor=white)](https://www.mysql.com/)
[![Bootstrap](https://img.shields.io/badge/UI-Bootstrap%205-7952B3?logo=bootstrap&logoColor=white)](https://getbootstrap.com/)
[![Chart.js](https://img.shields.io/badge/Charts-Chart.js-F5788D?logo=chartdotjs&logoColor=white)](https://www.chartjs.org/)

[Open the GitHub repository](https://github.com/amreshchaurasiyatechedu/EduSphere-Management-System) · [Getting started](#getting-started) · [Testing](#testing) · [Security](#security)

> **Project scope:** This repository contains an actively usable Django application, but does not include a published release, deployment configuration, or production-readiness certification. This README describes code that is present and calls out planned work separately.

## Contents

- [Overview](#overview)
- [Implemented features](#implemented-features)
- [Roles and permissions](#roles-and-permissions)
- [Technology stack](#technology-stack)
- [Architecture](#architecture)
- [Repository structure](#repository-structure)
- [Getting started](#getting-started)
- [Environment configuration](#environment-configuration)
- [Screenshots](#screenshots)
- [Data model](#data-model)
- [Security](#security)
- [Testing](#testing)
- [Roadmap and current scope](#roadmap-and-current-scope)
- [Troubleshooting](#troubleshooting)
- [Contributing](#contributing)
- [License](#license)
- [Author](#author)

## Overview

Schools and colleges often maintain student identity, staff details, attendance, academic setup, and fee records in disconnected processes. EduSphere brings those records into one Django-backed application with role-scoped access and related administrative workflows.

The application is intended for institutional administrators and staff, as well as students and parents who need access to their own or explicitly linked records. Its purpose is to support day-to-day administration using a shared relational data model rather than separate, duplicate student identities.

EduSphere is a single-institution application in its current form. Institution-level multi-tenancy, deployment automation, and operational infrastructure are not included in the repository.

## Implemented features

The features below are based on the configured Django apps, URL routes, views, and models in this repository.

### Accounts and authentication

- Custom Django user model with Super Admin, School Admin, Teacher, Staff, Student, Parent, and Accountant roles.
- Sign in using a username or email address.
- Admin-managed Student, Teacher, and Staff accounts linked to their existing profile records.
- First-use password changes for newly provisioned accounts, Django password validation, and password reset flows.
- Database-backed login throttling by account identifier and source IP.
- Activity records for selected authentication and administrative actions.

### Student, teacher, and staff records

- Searchable, paginated student, teacher, and staff lists with profile details.
- Student admission, class/section, guardian, contact, and optional address information.
- Employee IDs, departments, designations, contact details, and teacher-specific qualification/specialization fields.
- Optional profile images with server-side image validation and role-checked photo endpoints.
- Parent profiles linked to students through explicit parent/student relationships.
- Teacher access to student records is scoped to assigned groups and academic assignments; students and parents are scoped to their own or linked records.

### Dashboard, attendance, and fees

- Role-aware dashboard summaries, including attendance and fee collection figures where permitted.
- Daily attendance records with present, absent, late, and excused statuses; a student can have one attendance record per date.
- Fee categories, class/session fee structures, student fee assignments, and payment records.
- Fee balances are derived from the assigned fee and its payments. Fee payments can be recorded against an assignment or directly against a student.
- Transactional payment recording for assigned fees, printable PDF payment reports, and searchable payment history.

### Academic administration

School Admins can manage:

- Academic sessions, classes, sections, and rooms.
- Student enrollments and subject assignments.
- Examinations, exam schedules, and results.
- Weekly timetable entries, with validation for section, teacher, and room conflicts.

The academic models and management workflows are implemented. Student- and parent-facing timetable and results pages are not present in the current navigation.

### Communication and staff operations

- Administrative management of notices and events, including publication and audience fields.
- Leave application records with pending, approved, rejected, and cancelled statuses.
- Append-only activity records for selected application actions.

A notification data model exists, but a separate user-facing notification inbox is not currently exposed as a workflow.

### Digital ID cards and verification

- Authenticated users can access their own Digital ID page. Active, complete, linked Student, Teacher, and Staff profiles can receive a card automatically when saved or linked, subject to a current academic session.
- Super Admins can browse the centralized card list, filter accounts, issue cards for other users, revoke cards, and explicitly update a card's saved identity.
- Issuance reuses an existing non-revoked card for the current academic session; later sessions can have their own card records.
- Issued card identity is saved as a snapshot. Later profile edits do not silently rewrite that snapshot; an authorized explicit update action records the changed fields.
- Front/back card preview, browser printing, and two-page CR80-sized PDF downloads.
- QR codes contain a cryptographically random verification URL token, not the student's personal data or a database ID.
- Public verification reports card/account status and provides limited identity details. Additional details require authentication and the applicable role or Django permission.
- Institution name, logo, contact details, address, and signature text are configurable for cards.

School Admin is the application role used for principal-level administration; it is displayed as **Principal** on the relevant card layout. A Django staff account may be labeled **Admin** on its card, but **Admin** is not a separate `User.Role` choice.

## Roles and permissions

Role checks are enforced in views; navigation visibility is not the security boundary. A Django superuser receives elevated access through the application’s authorization helpers.

| Application role | Verified access |
|---|---|
| **Super Admin** | Elevated system access. Can manage the centralized Digital ID list and issue, revoke, or explicitly update cards for other users. |
| **School Admin** | Manages student, teacher, staff, and account records; attendance; academic setup; fee workflows; notices/events; leave records; and institution Digital ID settings. Displayed as **Principal** on a Digital ID card. |
| **Teacher** | Views students within assigned class/subject scopes and can use attendance workflows. |
| **Staff** | Uses the staff workspace and their linked employee record; does not receive administrative management access by virtue of the Staff role. |
| **Student** | Accesses their own student portal information and own Digital ID. |
| **Parent** | Accesses only students explicitly linked to their parent account, including the portal information exposed for those students. |
| **Accountant** | Uses fee collection, fee setup, payment reporting, and related dashboard information. Student profile access is more limited than School Admin access. |

The profile/account management views currently create linked login accounts for Students, Teachers, and Staff. Other application roles are supported by the user model and permission checks, but are not provisioned through that specific account-creation form.

## Technology stack

| Layer | Technologies | Notes |
|---|---|---|
| Runtime | Python | Python 3.13 is the project target; the repository does not declare a `python_requires` version. |
| Web framework | Django `>=5.2,<5.3` | Django views, forms, templates, authentication, messages, and ORM. |
| Database | MySQL 8.0 | Configured as the application database; PyMySQL is installed as the MySQL driver. |
| Test database | SQLite | `edusphere.test_settings` selects SQLite for automated tests. |
| Frontend | HTML, CSS, JavaScript | Server-rendered templates with custom responsive CSS and browser-side enhancements. |
| UI libraries | Bootstrap 5, Bootstrap Icons, Inter | Loaded from public CDNs in the base template. |
| Charts | Chart.js | Loaded from a public CDN for dashboard charts. |
| File and report handling | Pillow, ReportLab, `qrcode[pil]` | Validated image uploads, PDF reports/cards, and locally generated QR images. |
| Environment variables | `python-dotenv` | Loads a root `.env` file when present. |

Frontend libraries are not installed from `requirements.txt`; the base template references public CDNs, so those assets require network access in the browser.

## Architecture

EduSphere is a conventional server-rendered Django project. URL configuration dispatches requests to the core `school` app or to a domain app. Forms validate input, service functions handle selected transactional operations, and Django models persist the records through the ORM.

```mermaid
flowchart LR
    Browser[Browser: HTML, CSS, JavaScript] --> RootURLs[edusphere URL configuration]
    RootURLs --> SchoolViews[school views]
    RootURLs --> DomainViews[academics, finance, communication, operations views]
    SchoolViews --> SchoolForms[school forms]
    SchoolViews --> DomainServices[domain services]
    DomainViews --> DomainForms[domain forms]
    DomainViews --> DomainServices
    SchoolForms --> ORM[Django ORM and models]
    DomainForms --> ORM
    DomainServices --> ORM
    ORM --> MySQL[(MySQL application database)]
    Auth[Django authentication and role checks] -. guards .-> SchoolViews
    Auth -. guards .-> DomainViews
```

### Django apps

| App | Responsibility |
|---|---|
| `school` | Custom user and core people records, attendance, fee-payment compatibility model, authentication, account/profile management, dashboards, Digital IDs, and core workflows. |
| `apps.academics` | Academic sessions, classes, sections, enrollments, subjects, exam records, rooms, and timetables. |
| `apps.finance` | Fee categories, fee structures, student fee assignments, and payment-related services. Its `Payment` model is a proxy for the existing `school.FeePayment` table. |
| `apps.communication` | Notice, event, and notification data models and administrative notice/event workflows. |
| `apps.operations` | Leave application records and activity logging. |
| `edusphere` | Project settings and root URL, ASGI, and WSGI configuration. |

The `school.Staff` model is also a proxy over the existing `school.Employee` table; it does not create a second employee store.

## Repository structure

```text
.
├── apps/
│   ├── academics/       # Academic models, forms, services, views, URLs, tests
│   ├── communication/   # Notice/event models and workflows
│   ├── finance/         # Fee setup and payment services
│   └── operations/      # Leave and activity records
├── edusphere/           # Settings, root URLs, ASGI/WSGI, test settings
├── school/
│   ├── management/      # Local sample-data management command
│   ├── migrations/      # Core schema migrations
│   ├── views/           # Account, dashboard, ID, fee, attendance, and people views
│   ├── models.py
│   ├── forms.py
│   ├── urls.py
│   └── test_*.py        # Core workflow and regression tests
├── static/
│   ├── css/             # EduSphere and Digital ID styles
│   ├── img/             # Favicon
│   └── js/              # Shared and Digital ID interactions
├── templates/
│   ├── apps/
│   ├── registration/
│   └── school/
├── media/               # Local runtime uploads; ignored by Git
├── .env.example         # Safe environment-variable template
├── manage.py
└── requirements.txt
```

Secret `.env` files, SQLite databases, generated `staticfiles/`, Python bytecode, and runtime `media/` are excluded from the project tree above. Do not commit institutional or personal uploads.

## Getting started

These instructions use Windows PowerShell and the MySQL settings in `edusphere.settings`.

### Prerequisites

- Python 3.13 and `pip`.
- MySQL Server 8.0.
- Git.
- A terminal with permission to create a virtual environment and local `.env` file.

### 1. Clone the repository

```powershell
git clone https://github.com/amreshchaurasiyatechedu/EduSphere-Management-System.git
Set-Location .\EduSphere-Management-System
```

### 2. Create and activate a virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
```

If PowerShell blocks activation, use the Python executable in the virtual environment directly (for example, `.\.venv\Scripts\python.exe`) or follow your organization’s PowerShell policy.

### 3. Install Python dependencies

```powershell
python -m pip install -r requirements.txt
```

### 4. Create a MySQL database and application user

Connect to MySQL with an administrative account and run SQL like the following, replacing the password placeholder with a strong local value:

```sql
CREATE DATABASE edusphere_db
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

CREATE USER 'edusphere_app'@'127.0.0.1'
    IDENTIFIED BY 'replace-with-a-strong-local-password';

GRANT ALL PRIVILEGES ON edusphere_db.*
    TO 'edusphere_app'@'127.0.0.1';
```

Use an application-specific database user rather than MySQL `root`.

### 5. Configure the environment

Copy the safe template and edit `.env` with the database credentials and a generated Django secret:

```powershell
Copy-Item .env.example .env
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Put the generated value in `SECRET_KEY` in `.env`. Set `DB_USER=edusphere_app` and `DB_PASSWORD` to the password used above.

### 6. Apply migrations and create an administrator

```powershell
python manage.py migrate
python manage.py createsuperuser
```

The created Django superuser has elevated EduSphere access. Use **Django Admin** at `/django-admin/` for bootstrap and platform-level maintenance.

### 7. Start the development server

```powershell
python manage.py runserver
```

Open [http://127.0.0.1:8000/](http://127.0.0.1:8000/) and sign in with the superuser account. The custom sign-in form accepts a username or email address.

### Optional local demonstration data

After migrations, create linked demonstration records with:

```powershell
python manage.py generate_sample_data
```

The command only runs when `DEBUG=True`, prompts for a password and confirmation, validates the password, and does not reset existing account passwords. It can be rerun without intentionally duplicating its generated records. For non-interactive local use, `--password` is supported, but command-line arguments may be retained in shell history. Never use sample-data credentials or data in production.

## Environment configuration

The repository’s [`.env.example`](./.env.example) contains blank credential fields and comments. The following is a safe local template; all values marked as replacements are placeholders, not credentials:

```dotenv
SECRET_KEY=replace-with-a-generated-secret-key
DEBUG=True
ALLOWED_HOSTS=127.0.0.1,localhost

DB_NAME=edusphere_db
DB_USER=edusphere_app
DB_PASSWORD=replace-with-your-local-database-password
DB_HOST=127.0.0.1
DB_PORT=3306

EMAIL_HOST=localhost
EMAIL_PORT=25
EMAIL_HOST_USER=
EMAIL_HOST_PASSWORD=
EMAIL_USE_TLS=False
DEFAULT_FROM_EMAIL=EduSphere <noreply@example.com>

LOGIN_THROTTLE_IDENTITY_ATTEMPTS=5
LOGIN_THROTTLE_IP_ATTEMPTS=20
LOGIN_THROTTLE_WINDOW=900
PASSWORD_RESET_TIMEOUT=86400

DIGITAL_ID_VERIFY_MAX_REQUESTS=60
DIGITAL_ID_VERIFY_WINDOW=60

CSRF_TRUSTED_ORIGINS=
```

| Variable(s) | Purpose and default behavior |
|---|---|
| `SECRET_KEY` | Required when `DEBUG=False`; generate a unique value and keep it secret. |
| `DEBUG` | Defaults to `False` in settings. Use `True` only for local development. |
| `ALLOWED_HOSTS` | Comma-separated hostnames; defaults to `127.0.0.1,localhost`. |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `DB_HOST`, `DB_PORT` | MySQL connection. Defaults are `edusphere_db`, `root`, empty password, `127.0.0.1`, and `3306`; configure a least-privilege application user. |
| `EMAIL_BACKEND`, `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL` | Email delivery. With `DEBUG=True`, the default backend writes reset/credential messages to the console. Configure SMTP for real delivery. |
| `CSRF_TRUSTED_ORIGINS` | Optional comma-separated full origins, including scheme (for example, `https://school.example.org`) when the deployment requires them. Never add `null`. |
| `LOGIN_THROTTLE_IDENTITY_ATTEMPTS`, `LOGIN_THROTTLE_IP_ATTEMPTS`, `LOGIN_THROTTLE_WINDOW` | Failed-login limits and rolling window in seconds; defaults are 5, 20, and 900. |
| `PASSWORD_RESET_TIMEOUT` | Password-reset token lifetime in seconds; defaults to 86,400 (24 hours). |
| `DIGITAL_ID_VERIFY_MAX_REQUESTS`, `DIGITAL_ID_VERIFY_WINDOW` | Public Digital ID verification request limit and window in seconds; defaults are 60 per 60 seconds. |
| `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS`, `SECURE_HSTS_INCLUDE_SUBDOMAINS`, `SECURE_HSTS_PRELOAD` | Optional HTTPS/HSTS controls. Production defaults enable HTTPS redirect and one-year HSTS when `DEBUG=False`; verify proxy and domain configuration before changing them. |

The settings module reads `.env` with `python-dotenv` and does not override environment variables already set by the process. `.env` is ignored by Git. Never copy real database, SMTP, or Django secrets into documentation or source control.

## Screenshots

No application screenshots are checked into the repository. The files under local `media/` are runtime uploads, not documentation screenshots, and are not linked here.

> **Screenshots to add later:** reviewed captures of the role-aware dashboard, student management, staff/teacher management, attendance and fee workflows, Digital ID cards, and public QR verification. Add only approved, privacy-safe images before linking them from this section.

## Data model

The core identity records live in `school`; academic, fee, communication, and operations records are separated into their respective Django apps. Student and employee records can link to authentication accounts. Parent/student relationships are explicit join records. The `finance.Payment` and `school.Staff` models are proxies, not duplicate database tables.

```mermaid
erDiagram
    USER o|--o| STUDENT : optionally_links
    USER o|--o| EMPLOYEE : optionally_links
    USER o|--|| PARENT : owns
    EMPLOYEE ||--o| TEACHER : specializes_as
    DEPARTMENT o|--o{ EMPLOYEE : groups
    PARENT ||--o{ PARENT_STUDENT : links
    STUDENT ||--o{ PARENT_STUDENT : linked_to
    ACADEMIC_SESSION ||--o{ CLASSROOM : contains
    CLASSROOM ||--o{ SECTION : contains
    STUDENT ||--o{ ENROLLMENT : enrolled_in
    SECTION ||--o{ ENROLLMENT : includes
    TEACHER ||--o{ SUBJECT_ASSIGNMENT : teaches
    SECTION ||--o{ SUBJECT_ASSIGNMENT : offers
    SUBJECT ||--o{ SUBJECT_ASSIGNMENT : assigned
    STUDENT ||--o{ ATTENDANCE : has
    ACADEMIC_SESSION ||--o{ FEE_STRUCTURE : configures
    CLASSROOM ||--o{ FEE_STRUCTURE : priced_for
    FEE_CATEGORY ||--o{ FEE_STRUCTURE : categorizes
    STUDENT ||--o{ STUDENT_FEE : assigned
    FEE_STRUCTURE ||--o{ STUDENT_FEE : defines
    STUDENT ||--o{ PAYMENT : makes
    STUDENT_FEE o|--o{ PAYMENT : optionally_settles
    ACADEMIC_SESSION ||--o{ EXAMINATION : contains
    EXAMINATION ||--o{ EXAM_SCHEDULE : schedules
    SECTION ||--o{ EXAM_SCHEDULE : takes
    SUBJECT ||--o{ EXAM_SCHEDULE : tests
    EXAM_SCHEDULE ||--o{ RESULT : produces
    STUDENT ||--o{ RESULT : receives
    SECTION ||--o{ TIMETABLE : scheduled_for
    TEACHER ||--o{ TIMETABLE : teaches
    ROOM ||--o{ TIMETABLE : hosts
    USER ||--o{ DIGITAL_ID_CARD : holds
    ACADEMIC_SESSION ||--o{ DIGITAL_ID_CARD : scopes
    EMPLOYEE ||--o{ LEAVE_APPLICATION : requests
    USER o|--o{ ACTIVITY_LOG : performs
    USER ||--o{ NOTIFICATION : receives
```

The diagram omits non-relational fields and some supporting entities for readability. `InstitutionProfile` is a singleton-style institution settings record. Uploaded images are stored through Django file fields under `MEDIA_ROOT`; the database stores file names, not image contents. See the app model files for field definitions and constraints.

## Security

Security behavior visible in the current code includes:

- Django’s custom `AbstractUser` model, password hashing, configured password validators, and authentication middleware.
- Server-side role checks and object-scoped student and parent access.
- CSRF middleware and template form tokens for state-changing requests.
- `is_active` checks and first-use password-change handling for managed accounts.
- Login throttling by a keyed account identifier and IP address.
- Cryptographically random Digital ID tokens; personal student details and sequential database IDs are not encoded in QR URLs.
- Digital ID status checks for revoked cards, expired cards, and deactivated/ineligible accounts, plus per-IP public verification rate limits.
- Limited public verification details and permission-gated additional details; private profile photos use authorized application endpoints, while the verified student photo is intentionally part of public student ID verification.
- Image validation and non-identifying generated file names for profile uploads.
- Production-aware secure cookie, HTTPS redirect, HSTS, content-type, referrer, and frame settings.

These controls do not replace deployment review. For a real institution, use HTTPS, private media storage, protected database credentials, backups, SMTP configuration, monitored logs, and a reviewed operational security policy. Do not expose the entire `MEDIA_ROOT` as a public file directory.

## Testing

The isolated test settings use SQLite and do not require a MySQL server:

```powershell
python manage.py test --settings=edusphere.test_settings
```

Relevant test modules include:

- `school/tests.py`, `school/test_backend_crud.py`, and `school/test_digital_ids.py` for account, core workflow, and Digital ID behavior.
- `school/test_sample_data_command.py` for the local data-generation command.
- `apps/academics/tests.py`, `apps/finance/tests.py`, `apps/communication/tests.py`, and `apps/operations/tests.py` for domain models and services.

Run Django checks against the configured application settings and database:

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
```

Before deploying schema changes, review the migrations and back up the target database. Apply migrations only to the intended database:

```powershell
python manage.py migrate
python manage.py check --deploy
```

Passing the SQLite test suite is not a substitute for validating migrations and database behavior against the target MySQL 8.0 environment.

## Roadmap and current scope

### Present in the repository

- Role-aware school administration, core people records, attendance, and fee payment workflows.
- Administrative academic setup and record management.
- Notices/events, leave records, activity logging, and Digital ID issue/verification workflows.
- Django test settings and tests across the core and domain apps.

### Planned or not currently exposed as user workflows

- Student/parent-facing timetable, published results, and assigned-fee balance pages.
- Library and transport management, using the existing student identity rather than duplicating student records.
- AI-assisted student analytics and expanded academic reporting.
- A user-facing notification inbox and more complete communication delivery workflows.
- Institution tenancy and deployment/operations automation.

The repository does not identify a current active milestone, so no feature is labeled “in progress” here. The items above are not represented as implemented features.

## Troubleshooting

### MySQL connection errors

1. Confirm the MySQL service is running and accepting connections at `DB_HOST` and `DB_PORT`.
2. Verify `DB_NAME`, `DB_USER`, and `DB_PASSWORD` in `.env` and confirm the MySQL account has privileges on that database.
3. Check that the database uses `utf8mb4` and that the configured host matches the MySQL account’s host grant.

### Missing database columns or pending migrations

Do not reset or recreate a database to resolve a schema mismatch. Confirm which settings module and database are active, then inspect migration state:

```powershell
python manage.py showmigrations
python manage.py makemigrations --check --dry-run
```

Review the pending migrations and take a backup before applying the migration plan to MySQL:

```powershell
python manage.py migrate
```

### `SECRET_KEY` configuration error

Set `SECRET_KEY` in `.env` or the process environment. A secret is required when `DEBUG=False`. Generate a new value locally rather than reusing a key from another environment.

### Sign-in or password recovery

- Sign in with the account’s username or email address.
- Confirm that the account is active and linked to the expected profile.
- A newly created managed account must change its temporary password at first sign-in.
- In local development, password-reset and initial-credential emails are written to the console by the default email backend. Configure SMTP for real email delivery.
- Check the configured login throttle window if repeated failed attempts temporarily block sign-in.

### CSRF rejection

Keep `CsrfViewMiddleware` enabled and include `{% csrf_token %}` in internal POST forms. For a deployment on an additional HTTPS origin, configure that exact scheme-and-host origin in `CSRF_TRUSTED_ORIGINS`; do not trust the literal `null` origin or disable CSRF validation.

### Static files and uploaded media

- During local development, `DEBUG=True` enables Django's development static/media routes.
- For deployment, configure static collection and serving (including `python manage.py collectstatic --noinput`).
- Store user uploads privately and use the application's authorized photo endpoints; do not make all of `MEDIA_ROOT` public.

## Contributing

Contributions are welcome. No separate `CONTRIBUTING.md` is present, so use this lightweight workflow:

1. Fork the repository and create a focused branch, for example `feature/attendance-export`.
2. Keep changes scoped to one feature or fix and add or update focused tests.
3. Install dependencies and run the test suite, Django checks, and migration consistency check described above.
4. Review the diff for secrets, personal data, generated files, and unrelated changes.
5. Open a pull request describing the behavior change, tests run, and any migration or configuration impact.

For schema changes, include a migration and explain operational considerations. Do not include production data, `.env`, or uploaded media in a contribution.

## License

No `LICENSE`, `LICENCE`, or `COPYING` file is present in the repository. The project currently has **no specified open-source license**; do not assume that reuse, modification, or redistribution is permitted. Contact the project owner for licensing information.

## Author

**EduSphere project owner:** [amreshchaurasiyatechedu](https://github.com/amreshchaurasiyatechedu)

- [GitHub profile](https://github.com/amreshchaurasiyatechedu)
- [EduSphere repository](https://github.com/amreshchaurasiyatechedu/EduSphere-Management-System)
