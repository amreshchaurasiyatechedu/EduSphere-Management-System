# EduSphere QA Report

Date: 2026-11-20

## Scope

- Django navigation routes and role protection
- Authentication and password forms
- Student, teacher, staff, attendance, and fee workflows
- Academic, finance setup, communication, and leave CRUD
- Parent/student portals
- Fee PDF report
- Desktop, tablet, and mobile layout
- Browser console output and page overflow
- Django migrations and database validation

## Automated test results

Passed:

- Django system checks: 0 issues
- Migration check: no pending migrations
- Complete Django suite: 45 tests passed
- Focused route, CRUD, validation, role, and object-access tests passed
- Fee PDF generation test passed
- Parent/student isolation tests passed
- Teacher scope tests passed
- CSRF deletion test passed
- Upload format/size and private photo tests passed

## Browser route verification

The administrator browser session returned HTTP 200 for:

- Dashboard
- Students, staff, and teacher lists
- Attendance
- Academic sessions, classes, subjects, sections, enrollments, examinations, and timetable
- Fee ledger and payment form
- Fee categories, structures, and student fee assignments
- Notices and events
- Leave applications
- Profile and password change

No page-level horizontal overflow was found at 390 px or 768 px. Student tables use contained horizontal scrolling at tablet width. No application JavaScript exceptions were observed.

Console 403 entries occurred only while deliberately requesting routes outside the active role's authorization matrix.

## Role matrix

| Role | Authorized modules verified | Unauthorized modules rejected |
|---|---|---|
| Super Admin | Dashboard and all administrative modules | Portal routes by role design |
| School Admin | Dashboard and all administrative modules | Portal routes by role design |
| Teacher | Dashboard, students, attendance, profile | Staff, fees, academics, communication, operations |
| Student | Dashboard, linked student portal, profile | Administration and finance |
| Parent | Dashboard, linked-child portal, profile | Administration and finance |
| Accountant | Dashboard, fees and finance setup, profile | Student register, academics, communication, operations |

## Responsive verification

- 390x844 mobile: no document-level horizontal overflow
- 768x1024 tablet: no document-level horizontal overflow; table scroll is contained
- Desktop administrator routes: no document-level horizontal overflow
- Mobile sidebar and navigation behavior verified
- Reduced-motion behavior is CSS-protected

## Database operations

- Test database migrations applied successfully
- No pending model migrations
- Test suite uses SQLite only; MySQL 8 was not available during browser QA
- Transactional payment and timetable service tests passed

## Reproducible failures

No reproducible application failures were found.

## Unresolved issues

- Direct MySQL 8 integration and migration verification remain pending because no local MySQL listener is available.
- Real browser testing with Python 3.13/MySQL 8 is pending a provisioned local or deployment environment.
- CDN-hosted Bootstrap Icons, Chart.js, and Inter require internet access.
- No institutional screenshots are checked into the repository.
- HSTS subdomain/preload deployment settings require confirmation of the target domain.
