from datetime import timedelta
from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.auth.models import Permission
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from apps.academics.models import AcademicSession
from apps.operations.models import ActivityLog
from .id_cards import ensure_digital_id_for_profile, get_or_issue_digital_id, identity_for_card
from .models import Department, DigitalIDCard, Employee, InstitutionProfile, Parent, Student, Teacher, User


TEST_FILE_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


class DigitalIDWorkflowTests(TestCase):
    def setUp(self):
        self.session = AcademicSession.objects.create(
            name="2026-2027",
            start_date=timezone.localdate().replace(month=4, day=1),
            end_date=timezone.localdate().replace(month=4, day=1).replace(year=timezone.localdate().year + 1)
            - timedelta(days=1),
            is_current=True,
        )
        self.student_user = User.objects.create_user(
            username="digital-student",
            email="student@school.test",
            password="test-password-only",
            role=User.Role.STUDENT,
        )
        self.student = Student.objects.create(
            user=self.student_user,
            admission_number="ES-DIG-100",
            first_name="Aarav",
            last_name="Shah",
            email="student@school.test",
            grade="Grade 8",
            section="A",
            guardian_name="Mira Shah",
            guardian_phone="9876543210",
            address="Private address, never public",
        )
        self.admin = User.objects.create_user(
            username="digital-admin",
            password="test-password-only",
            role=User.Role.SCHOOL_ADMIN,
        )
        self.super_admin = User.objects.create_user(
            username="digital-super-admin",
            email="super-admin@school.test",
            password="test-password-only",
            role=User.Role.SUPER_ADMIN,
        )

    def test_student_can_open_a_card_with_random_qr_and_session_validity(self):
        self.client.force_login(self.student_user)

        page = self.client.get(reverse("digital_id_card"))
        self.assertEqual(page.status_code, 200)
        self.assertFalse(DigitalIDCard.objects.filter(user=self.student_user).exists())
        self.assertContains(page, "Generate digital ID")
        self.assertRedirects(
            self.client.post(reverse("digital_id_self_issue")),
            reverse("digital_id_card"),
        )
        response = self.client.get(reverse("digital_id_card"))

        self.assertEqual(response.status_code, 200)
        card = DigitalIDCard.objects.get(user=self.student_user)
        self.assertEqual(card.valid_until, self.session.end_date)
        self.assertEqual(len(card.token), 43)
        self.assertNotIn(self.student.admission_number, card.token)
        self.assertNotIn(self.student.email, card.token)
        self.assertTrue(response.context["qr_data"].startswith("data:image/png;base64,"))
        self.assertIn(card.token, response.context["verification_url"])
        self.assertTrue(ActivityLog.objects.filter(action="digital_id.issued").exists())

    def test_self_issuance_requires_valid_csrf_and_succeeds_with_token(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.student_user)
        request_host = {"HTTP_HOST": "127.0.0.1:9000"}
        page = client.get(reverse("digital_id_card"), **request_host)
        csrf_token = page.cookies["csrftoken"].value

        rejected = client.post(reverse("digital_id_self_issue"), **request_host)
        self.assertEqual(rejected.status_code, 403)
        self.assertFalse(DigitalIDCard.objects.filter(user=self.student_user).exists())

        null_origin = client.post(
            reverse("digital_id_self_issue"),
            HTTP_ORIGIN="null",
            HTTP_X_CSRFTOKEN=csrf_token,
            **request_host,
        )
        self.assertEqual(null_origin.status_code, 403)

        issued = client.post(
            reverse("digital_id_self_issue"),
            HTTP_X_CSRFTOKEN=csrf_token,
            HTTP_ORIGIN="http://127.0.0.1:9000",
            **request_host,
        )
        self.assertRedirects(issued, reverse("digital_id_card"))
        self.assertTrue(DigitalIDCard.objects.filter(user=self.student_user).exists())

    def test_super_admin_issue_form_is_same_origin_and_csrf_protected(self):
        self.client.force_login(self.super_admin)

        response = self.client.get(reverse("digital_id_user_card", args=[self.student_user.pk]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'data-digital-id-post')
        self.assertContains(response, 'name="csrfmiddlewaretoken"')
        self.assertContains(
            response,
            f'action="{reverse("digital_id_issue", args=[self.student_user.pk])}"',
        )

    def test_update_and_revoke_require_valid_csrf_and_succeed(self):
        card, _ = get_or_issue_digital_id(self.student_user)
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.super_admin)
        request_host = {"HTTP_HOST": "127.0.0.1:9000"}
        page = client.get(
            reverse("digital_id_user_card", args=[self.student_user.pk]),
            **request_host,
        )
        csrf_token = page.cookies["csrftoken"].value
        update_url = reverse("digital_id_update", args=[card.pk])
        revoke_url = reverse("digital_id_revoke", args=[card.pk])
        self.assertContains(page, f'action="{update_url}"')
        self.assertContains(page, f'action="{revoke_url}"')
        self.assertContains(page, 'data-digital-id-post')
        card_identity = (card.card_number, card.token, card.issued_at)

        rejected_update = client.post(
            update_url,
            HTTP_ORIGIN="null",
            HTTP_X_CSRFTOKEN=csrf_token,
            **request_host,
        )
        rejected_revoke = client.post(
            revoke_url,
            HTTP_ORIGIN="null",
            HTTP_X_CSRFTOKEN=csrf_token,
            **request_host,
        )
        self.assertEqual(rejected_update.status_code, 403)
        self.assertEqual(rejected_revoke.status_code, 403)

        accepted_update = client.post(
            update_url,
            HTTP_ORIGIN="http://127.0.0.1:9000",
            HTTP_X_CSRFTOKEN=csrf_token,
            **request_host,
        )
        self.assertRedirects(
            accepted_update,
            reverse("digital_id_user_card", args=[self.student_user.pk]),
        )
        accepted_revoke = client.post(
            revoke_url,
            HTTP_ORIGIN="http://127.0.0.1:9000",
            HTTP_X_CSRFTOKEN=csrf_token,
            **request_host,
        )
        self.assertRedirects(
            accepted_revoke,
            reverse("digital_id_user_card", args=[self.student_user.pk]),
        )
        card.refresh_from_db()
        self.assertEqual(DigitalIDCard.objects.filter(user=self.student_user).count(), 1)
        self.assertEqual((card.card_number, card.token, card.issued_at), card_identity)
        self.assertIsNotNone(card.revoked_at)

    def test_public_student_verification_shows_minimum_information(self):
        card, _ = get_or_issue_digital_id(self.student_user)

        response = self.client.get(reverse("digital_id_verify", args=[card.token]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Valid")
        self.assertContains(response, "Aarav Shah")
        self.assertContains(response, "ES-DIG-100")
        self.assertContains(response, "Grade 8")
        self.assertContains(response, "2026-2027")
        self.assertNotContains(response, "Private address")
        self.assertNotContains(response, "9876543210")
        self.assertNotContains(response, "Mira Shah")
        self.assertNotContains(response, "student@school.test")

    def test_authorized_staff_can_see_additional_verification_details(self):
        staff_user = User.objects.create_user(
            username="digital-staff",
            password="test-password-only",
            role=User.Role.STAFF,
        )
        Employee.objects.create(
            user=staff_user,
            employee_id="ES-STAFF-1",
            first_name="Staff",
            last_name="Member",
            designation="Office staff",
        )
        permission = Permission.objects.get(
            content_type__app_label="school",
            codename="view_digital_id_sensitive_details",
        )
        staff_user.user_permissions.add(permission)
        card, _ = get_or_issue_digital_id(self.student_user)
        self.client.force_login(staff_user)

        response = self.client.get(reverse("digital_id_verify", args=[card.token]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Private address")
        self.assertContains(response, "9876543210")
        self.assertContains(response, "student@school.test")

    def test_nonprivileged_user_sees_public_details_only(self):
        parent_user = User.objects.create_user(
            username="digital-parent",
            password="test-password-only",
            role=User.Role.PARENT,
        )
        card, _ = get_or_issue_digital_id(self.student_user)
        self.client.force_login(parent_user)

        response = self.client.get(reverse("digital_id_verify", args=[card.token]))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Aarav Shah")
        self.assertNotContains(response, "Private address")
        self.assertNotContains(response, "9876543210")
        self.assertNotContains(response, "Mira Shah")
        self.assertNotContains(response, "student@school.test")

    def test_statuses_cover_invalid_expired_deactivated_and_revoked_cards(self):
        card, _ = get_or_issue_digital_id(self.student_user)
        self.assertEqual(
            self.client.get(reverse("digital_id_verify", args=["not-a-valid-token"])).status_code,
            404,
        )

        expired = DigitalIDCard.objects.create(
            user=User.objects.create_user(
                username="expired-student",
                password="test-password-only",
                role=User.Role.STUDENT,
            ),
            session=self.session,
            valid_until=timezone.localdate() - timedelta(days=1),
        )
        Student.objects.create(
            user=expired.user,
            admission_number="ES-DIG-101",
            first_name="Expired",
            last_name="Student",
            grade="Grade 7",
            guardian_name="Guardian",
            guardian_phone="1234567890",
        )
        expired_response = self.client.get(reverse("digital_id_verify", args=[expired.token]))
        self.assertContains(expired_response, "Expired")

        card.user.is_active = False
        card.user.save(update_fields=["is_active"])
        deactivated_response = self.client.get(reverse("digital_id_verify", args=[card.token]))
        self.assertContains(deactivated_response, "Deactivated account")

        card.user.is_active = True
        card.user.save(update_fields=["is_active"])
        card.revoked_at = timezone.now()
        card.save(update_fields=["revoked_at"])
        revoked_response = self.client.get(reverse("digital_id_verify", args=[card.token]))
        self.assertContains(revoked_response, "Revoked")

    def test_card_requires_current_session_and_enrolled_student_profile(self):
        self.session.is_current = False
        self.session.save(update_fields=["is_current", "current_key"])
        self.client.force_login(self.student_user)

        response = self.client.get(reverse("digital_id_card"))
        self.assertContains(response, "Generate digital ID")
        response = self.client.post(reverse("digital_id_self_issue"), follow=True)

        self.assertContains(response, "Set a non-expired current academic session")
        self.assertFalse(DigitalIDCard.objects.filter(user=self.student_user).exists())

        self.session.is_current = True
        self.session.save(update_fields=["is_current", "current_key"])
        card, _ = get_or_issue_digital_id(self.student_user)
        self.student.status = Student.Status.WITHDRAWN
        self.student.save(update_fields=["status"])
        verification = self.client.get(reverse("digital_id_verify", args=[card.token]))
        self.assertContains(verification, "Deactivated account")

    def test_student_address_is_optional_and_saved_by_existing_student_form(self):
        from .forms import StudentForm

        data = {
            "admission_number": "ES-DIG-102",
            "first_name": "No",
            "last_name": "Address",
            "email": "",
            "date_of_birth": "",
            "grade": "Grade 5",
            "section": "",
            "guardian_name": "Guardian",
            "guardian_phone": "1234567890",
            "address": "",
            "photo": "",
            "status": Student.Status.ENROLLED,
            "admitted_on": timezone.localdate().isoformat(),
        }
        form = StudentForm(data=data)

        self.assertTrue(form.is_valid(), form.errors)
        student = form.save()
        self.assertEqual(student.address, "")

    def test_super_admin_can_manage_cards_and_revoke(self):
        self.client.force_login(self.super_admin)
        self.assertEqual(self.client.get(reverse("digital_id_list")).status_code, 200)

        issue_response = self.client.post(
            reverse("digital_id_issue", args=[self.student_user.pk])
        )
        card = DigitalIDCard.objects.get(user=self.student_user)
        self.assertRedirects(issue_response, reverse("digital_id_user_card", args=[self.student_user.pk]))
        revoke_response = self.client.post(reverse("digital_id_revoke", args=[card.pk]))
        self.assertRedirects(revoke_response, reverse("digital_id_user_card", args=[self.student_user.pk]))
        card.refresh_from_db()
        self.assertIsNotNone(card.revoked_at)
        self.assertTrue(ActivityLog.objects.filter(action="digital_id.revoked").exists())

    def test_principal_can_manage_institution_settings_but_not_others_cards(self):
        self.client.force_login(self.admin)
        settings_response = self.client.post(
            reverse("digital_id_settings"),
            {
                "name": "North School",
                "contact_phone": "1112223333",
                "emergency_phone": "9998887777",
                "email": "office@school.test",
                "address": "Institution address",
                "authorized_signatory": "Principal",
                "signatory_title": "Principal",
            },
        )
        self.assertRedirects(settings_response, reverse("digital_id_settings"))
        self.assertEqual(InstitutionProfile.objects.get().name, "North School")
        self.assertEqual(self.client.get(reverse("digital_id_list")).status_code, 403)
        self.assertEqual(
            self.client.post(reverse("digital_id_issue", args=[self.student_user.pk])).status_code,
            403,
        )
        card, _ = get_or_issue_digital_id(self.student_user)
        self.assertEqual(
            self.client.post(reverse("digital_id_revoke", args=[card.pk])).status_code,
            403,
        )

    def test_institution_settings_keep_existing_logo_when_unchanged(self):
        self.client.force_login(self.super_admin)
        settings_url = reverse("digital_id_settings")
        image_buffer = BytesIO()
        Image.new("RGB", (4, 6), color=(107, 74, 46)).save(image_buffer, format="PNG")

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root, STORAGES=TEST_FILE_STORAGES):
                profile = InstitutionProfile.objects.create(name="Logo Test School")
                profile.logo.save(
                    "existing.png",
                    SimpleUploadedFile("existing.png", image_buffer.getvalue(), content_type="image/png"),
                )
                original_name = profile.logo.name

                page = self.client.get(settings_url)
                logo_html = str(page.context["form"]["logo"])
                self.assertIn("Remove current logo", logo_html)
                self.assertNotIn("checked", logo_html)
                self.assertEqual(page.context["form"]["logo"].value().name, original_name)

                response = self.client.post(
                    settings_url,
                    {
                        "name": "Logo Test School Updated",
                        "contact_phone": "1112223333",
                        "emergency_phone": "9998887777",
                        "email": "office@school.test",
                        "address": "Institution address",
                        "authorized_signatory": "Principal",
                        "signatory_title": "Principal",
                    },
                )

                self.assertRedirects(response, settings_url)
                profile.refresh_from_db()
                self.assertEqual(profile.logo.name, original_name)
                self.assertTrue(profile.logo.storage.exists(original_name))
                profile.logo.close()

    def test_institution_settings_replace_or_explicitly_clear_logo(self):
        self.client.force_login(self.super_admin)
        settings_url = reverse("digital_id_settings")
        image_buffer = BytesIO()
        Image.new("RGB", (4, 6), color=(107, 74, 46)).save(image_buffer, format="PNG")
        upload_data = image_buffer.getvalue()

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root, STORAGES=TEST_FILE_STORAGES):
                profile = InstitutionProfile.objects.create(name="Logo Test School")
                profile.logo.save(
                    "existing.png",
                    SimpleUploadedFile("existing.png", upload_data, content_type="image/png"),
                )
                original_name = profile.logo.name
                settings = {
                    "name": "Logo Test School",
                    "contact_phone": "",
                    "emergency_phone": "",
                    "email": "",
                    "address": "",
                    "authorized_signatory": "",
                    "signatory_title": "",
                }

                replace_response = self.client.post(
                    settings_url,
                    {
                        **settings,
                        "logo": SimpleUploadedFile("replacement.png", upload_data, content_type="image/png"),
                    },
                )

                self.assertRedirects(replace_response, settings_url)
                profile.refresh_from_db()
                replacement_name = profile.logo.name
                self.assertNotEqual(replacement_name, original_name)
                self.assertTrue(profile.logo.storage.exists(replacement_name))
                self.assertTrue(profile.logo.storage.exists(original_name))

                clear_response = self.client.post(settings_url, {**settings, "logo-clear": "on"})

                self.assertRedirects(clear_response, settings_url)
                profile.refresh_from_db()
                self.assertFalse(profile.logo)
                self.assertTrue(profile.logo.storage.exists(replacement_name))

    def test_institution_settings_explain_conflicting_logo_upload_and_clear(self):
        self.client.force_login(self.super_admin)
        settings_url = reverse("digital_id_settings")
        image_buffer = BytesIO()
        Image.new("RGB", (4, 6), color=(107, 74, 46)).save(image_buffer, format="PNG")

        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root, STORAGES=TEST_FILE_STORAGES):
                profile = InstitutionProfile.objects.create(name="Logo Test School")
                profile.logo.save(
                    "existing.png",
                    SimpleUploadedFile("existing.png", image_buffer.getvalue(), content_type="image/png"),
                )
                original_name = profile.logo.name

                response = self.client.post(
                    settings_url,
                    {
                        "name": "Logo Test School",
                        "contact_phone": "",
                        "emergency_phone": "",
                        "email": "",
                        "address": "",
                        "authorized_signatory": "",
                        "signatory_title": "",
                        "logo": SimpleUploadedFile(
                            "replacement.png",
                            image_buffer.getvalue(),
                            content_type="image/png",
                        ),
                        "logo-clear": "on",
                    },
                )

                self.assertEqual(response.status_code, 200)
                self.assertContains(response, "Choose either a new logo or remove the current logo, not both.")
                profile.refresh_from_db()
                self.assertEqual(profile.logo.name, original_name)

    def test_non_admin_cannot_manage_others_or_institution_settings(self):
        self.client.force_login(self.student_user)

        self.assertEqual(self.client.get(reverse("digital_id_list")).status_code, 403)
        self.assertEqual(self.client.get(reverse("digital_id_settings")).status_code, 403)
        self.assertEqual(
            self.client.post(reverse("digital_id_issue", args=[self.admin.pk])).status_code,
            403,
        )
        self.assertEqual(
            self.client.get(reverse("digital_id_user_card", args=[self.admin.pk])).status_code,
            403,
        )

    def test_each_existing_account_role_can_receive_a_digital_id(self):
        for index, role in enumerate(
            [
                User.Role.SUPER_ADMIN,
                User.Role.SCHOOL_ADMIN,
                User.Role.TEACHER,
                User.Role.STAFF,
                User.Role.PARENT,
                User.Role.ACCOUNTANT,
            ],
            start=1,
        ):
            user = User.objects.create_user(
                username=f"digital-role-{index}",
                password="test-password-only",
                role=role,
                first_name="Role",
                last_name=str(index),
            )
            if role in {User.Role.TEACHER, User.Role.STAFF}:
                employee = Employee.objects.create(
                    user=user,
                    employee_id=f"ES-ROLE-{index}",
                    first_name="Role",
                    last_name=str(index),
                    designation=role.label,
                )
                if role == User.Role.TEACHER:
                    Teacher.objects.create(staff=employee)
            elif role == User.Role.PARENT:
                Parent.objects.create(user=user)

            self.client.force_login(user)
            response = self.client.post(reverse("digital_id_self_issue"))

            self.assertRedirects(response, reverse("digital_id_card"))
            self.assertTrue(DigitalIDCard.objects.filter(user=user).exists(), role)

    def test_super_admin_can_issue_ids_for_all_roles_and_their_own_card(self):
        teacher_user = User.objects.create_user(
            username="central-teacher",
            password="test-password-only",
            role=User.Role.TEACHER,
        )
        teacher_employee = Employee.objects.create(
            user=teacher_user,
            employee_id="ES-CENTRAL-T",
            first_name="Tina",
            last_name="Teacher",
            designation="Teacher",
        )
        Teacher.objects.create(staff=teacher_employee)
        staff_user = User.objects.create_user(
            username="central-staff",
            password="test-password-only",
            role=User.Role.STAFF,
        )
        Employee.objects.create(
            user=staff_user,
            employee_id="ES-CENTRAL-S",
            first_name="Sam",
            last_name="Staff",
            designation="Office staff",
        )
        admin_user = User.objects.create_user(
            username="central-admin",
            password="test-password-only",
            role=User.Role.ACCOUNTANT,
            is_staff=True,
            designation="System administrator",
        )
        target_users = [self.student_user, teacher_user, staff_user, self.admin, admin_user]
        self.client.force_login(self.super_admin)

        for user in target_users:
            response = self.client.post(reverse("digital_id_issue", args=[user.pk]))
            self.assertRedirects(response, reverse("digital_id_user_card", args=[user.pk]))
            self.assertTrue(DigitalIDCard.objects.filter(user=user).exists())

        own_response = self.client.post(reverse("digital_id_self_issue"))
        self.assertRedirects(own_response, reverse("digital_id_card"))
        self.assertTrue(DigitalIDCard.objects.filter(user=self.super_admin).exists())
        self.assertEqual(
            identity_for_card(DigitalIDCard.objects.get(user=admin_user))["role"],
            "Admin",
        )

    def test_repeated_issue_reuses_same_card_number_token_and_issue_date(self):
        self.client.force_login(self.super_admin)
        issue_url = reverse("digital_id_issue", args=[self.student_user.pk])

        first_response = self.client.post(issue_url)
        card = DigitalIDCard.objects.get(user=self.student_user)
        original = (card.pk, card.card_number, card.token, card.issued_at)
        second_response = self.client.post(issue_url)
        card.refresh_from_db()

        self.assertRedirects(first_response, reverse("digital_id_user_card", args=[self.student_user.pk]))
        self.assertRedirects(second_response, reverse("digital_id_user_card", args=[self.student_user.pk]))
        self.assertEqual(DigitalIDCard.objects.filter(user=self.student_user).count(), 1)
        self.assertEqual((card.pk, card.card_number, card.token, card.issued_at), original)

    def test_django_superuser_with_default_student_role_gets_an_admin_card(self):
        superuser = User.objects.create_superuser(
            username="digital-django-superuser",
            email="superuser@school.test",
            password="test-password-only",
        )
        self.client.force_login(superuser)

        self.client.post(reverse("digital_id_self_issue"))
        response = self.client.get(reverse("digital_id_card"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["identity"]["role"], "Super Admin")
        card = DigitalIDCard.objects.get(user=superuser)
        verification = self.client.get(reverse("digital_id_verify", args=[card.token]))
        self.assertContains(verification, "Super Admin")
        self.assertNotContains(verification, self.student.admission_number)

    def test_public_verification_photo_is_served_only_for_a_valid_student_card(self):
        image_buffer = BytesIO()
        Image.new("RGB", (4, 6), color=(107, 74, 46)).save(image_buffer, format="PNG")
        photo = SimpleUploadedFile("student.png", image_buffer.getvalue(), content_type="image/png")
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                self.student.photo.save("student.png", photo, save=True)
                card, _ = get_or_issue_digital_id(self.student_user)

                response = self.client.get(reverse("digital_id_photo", args=[card.token]))
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response["Content-Type"], "image/png")
                self.assertEqual(response["Cache-Control"], "private, no-store")
                response.close()

                card.revoked_at = timezone.now()
                card.save(update_fields=["revoked_at"])
                self.assertEqual(self.client.get(reverse("digital_id_photo", args=[card.token])).status_code, 404)

    def test_admin_identity_uses_optional_user_fields_and_school_admin_maps_to_principal(self):
        image_buffer = BytesIO()
        Image.new("RGB", (4, 6), color=(107, 74, 46)).save(image_buffer, format="PNG")
        photo = SimpleUploadedFile("admin.png", image_buffer.getvalue(), content_type="image/png")
        with TemporaryDirectory() as media_root:
            with override_settings(MEDIA_ROOT=media_root):
                from .forms import ProfileForm

                form = ProfileForm(
                    data={
                        "first_name": "Anita",
                        "last_name": "Principal",
                        "email": "principal@school.test",
                        "phone": "1234567890",
                        "designation": "Principal",
                    },
                    files={"profile_photo": photo},
                    instance=self.admin,
                )
                self.assertTrue(form.is_valid(), form.errors)
                self.admin = form.save()
                card, _ = get_or_issue_digital_id(self.admin)
                identity = identity_for_card(card)

                self.assertEqual(identity["role"], "Principal")
                self.assertEqual(identity["identifier"], self.admin.username)
                self.assertEqual(identity["identifier_label"], "Admin ID")
                self.assertEqual(identity["subtitle"], "Principal")
                self.assertEqual(identity["phone"], "1234567890")
                self.assertEqual(identity["email"], "principal@school.test")
                self.assertTrue(identity["photo"])
                self.client.force_login(self.admin)
                response = self.client.get(reverse("digital_id_pdf"))
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.content.startswith(b"%PDF"))
                response.close()

        super_admin_card, _ = get_or_issue_digital_id(self.super_admin)
        super_admin_identity = identity_for_card(super_admin_card)
        self.assertEqual(super_admin_identity["role"], "Super Admin")
        self.assertEqual(super_admin_identity["identifier_label"], "Admin ID")
        self.assertEqual(super_admin_identity["subtitle"], "Administrator")

    def test_profile_form_only_exposes_admin_identity_fields_to_admin_roles(self):
        from .forms import ProfileForm

        admin_form = ProfileForm(instance=self.admin)
        student_form = ProfileForm(instance=self.student_user)

        self.assertIn("phone", admin_form.fields)
        self.assertIn("designation", admin_form.fields)
        self.assertIn("profile_photo", admin_form.fields)
        self.assertNotIn("phone", student_form.fields)
        self.assertNotIn("designation", student_form.fields)
        self.assertNotIn("profile_photo", student_form.fields)

    def test_teacher_and_staff_cards_use_employee_profile_fields(self):
        department = Department.objects.create(name="Science", code="SCI")
        for role, username, employee_id in (
            (User.Role.TEACHER, "digital-card-teacher", "ES-TEACHER-1"),
            (User.Role.STAFF, "digital-card-staff", "ES-STAFF-2"),
        ):
            user = User.objects.create_user(
                username=username,
                password="test-password-only",
                role=role,
                email=f"{username}@school.test",
            )
            employee = Employee.objects.create(
                user=user,
                employee_id=employee_id,
                first_name="Role",
                last_name="Profile",
                designation=role.label,
                email=f"official-{username}@school.test",
                phone="1234567890",
                department=department,
            )
            if role == User.Role.TEACHER:
                Teacher.objects.create(staff=employee)
            card, _ = get_or_issue_digital_id(user)
            identity = identity_for_card(card)

            self.assertEqual(identity["identifier"], employee_id)
            self.assertEqual(identity["identifier_label"], "Employee ID")
            self.assertEqual(identity["subtitle"], role.label)
            self.assertEqual(identity["group"], "Science")
            self.assertEqual(identity["group_label"], "Department")
            self.assertEqual(identity["academic_year"], self.session.name if role == User.Role.TEACHER else "")
            self.assertEqual(identity["email"], f"official-{username}@school.test")

    def test_admin_can_filter_id_cards_by_role_class_section_department_and_year(self):
        staff_user = User.objects.create_user(
            username="digital-filter-staff",
            password="test-password-only",
            role=User.Role.STAFF,
        )
        department = Department.objects.create(name="Administration", code="ADMIN")
        Employee.objects.create(
            user=staff_user,
            employee_id="ES-FILTER-1",
            first_name="Filter",
            last_name="Staff",
            designation="Office staff",
            department=department,
        )
        Student.objects.create(
            user=User.objects.create_user(
                username="digital-filter-student",
                password="test-password-only",
                role=User.Role.STUDENT,
            ),
            admission_number="ES-FILTER-2",
            first_name="Filtered",
            last_name="Student",
            grade="Grade 7",
            section="B",
            guardian_name="Guardian",
            guardian_phone="1234567890",
        )
        get_or_issue_digital_id(self.student_user)
        get_or_issue_digital_id(staff_user)

        self.client.force_login(self.super_admin)
        student_response = self.client.get(
            reverse("digital_id_list"),
            {
                "role": User.Role.STUDENT,
                "grade": "Grade 8",
                "section": "A",
                "session": self.session.pk,
            },
        )
        self.assertEqual([row["user"] for row in student_response.context["rows"]], [self.student_user])

        staff_response = self.client.get(
            reverse("digital_id_list"),
            {"role": User.Role.STAFF, "department": department.pk},
        )
        self.assertEqual([row["user"] for row in staff_response.context["rows"]], [staff_user])

    def test_digital_id_pdf_is_available_to_owner_and_admin_only(self):
        get_or_issue_digital_id(self.student_user)
        self.client.force_login(self.student_user)

        own_pdf = self.client.get(reverse("digital_id_pdf"))
        self.assertEqual(own_pdf.status_code, 200)
        self.assertEqual(own_pdf["Content-Type"], "application/pdf")
        self.assertTrue(own_pdf.content.startswith(b"%PDF"))
        self.assertEqual(own_pdf.content.count(b"/Type /Page\n"), 2)
        self.assertEqual(own_pdf["Cache-Control"], "private, no-store")
        self.assertEqual(
            self.client.get(reverse("digital_id_user_pdf", args=[self.admin.pk])).status_code,
            403,
        )

        self.client.force_login(self.super_admin)
        admin_pdf = self.client.get(reverse("digital_id_user_pdf", args=[self.student_user.pk]))
        self.assertEqual(admin_pdf.status_code, 200)
        self.assertEqual(admin_pdf["Content-Type"], "application/pdf")
        admin_pdf.close()

    def test_digital_id_preview_flip_pdf_and_dashboard_entry_are_rendered(self):
        get_or_issue_digital_id(self.student_user)
        self.client.force_login(self.student_user)
        card_page = self.client.get(reverse("digital_id_card"))
        self.assertContains(card_page, "data-id-card-flip")
        self.assertContains(card_page, "Download PDF")

        self.client.force_login(self.super_admin)
        dashboard = self.client.get(reverse("dashboard"))
        self.assertContains(dashboard, "My Digital ID")
        self.assertContains(dashboard, "Manage ID cards")

    def test_profile_edits_preserve_card_snapshot_until_super_admin_updates_it(self):
        self.client.force_login(self.admin)
        student_data = {
            "admission_number": self.student.admission_number,
            "first_name": self.student.first_name,
            "last_name": self.student.last_name,
            "email": self.student.email,
            "date_of_birth": "",
            "grade": self.student.grade,
            "section": self.student.section,
            "guardian_name": self.student.guardian_name,
            "guardian_phone": self.student.guardian_phone,
            "address": self.student.address,
            "status": Student.Status.ENROLLED,
            "admitted_on": self.student.admitted_on.isoformat(),
        }
        response = self.client.post(reverse("student_edit", args=[self.student.pk]), student_data)
        self.assertRedirects(response, reverse("student_detail", args=[self.student.pk]))
        self.assertEqual(DigitalIDCard.objects.filter(user=self.student_user).count(), 1)

        student_data["last_name"] = "Updated"
        self.client.post(reverse("student_edit", args=[self.student.pk]), student_data)
        self.assertEqual(DigitalIDCard.objects.filter(user=self.student_user).count(), 1)
        card = DigitalIDCard.objects.get(user=self.student_user)
        original_card = (card.card_number, card.token, card.issued_at)
        self.assertEqual(identity_for_card(card)["name"], "Aarav Shah")

        self.client.force_login(self.student_user)
        self.assertEqual(
            self.client.post(reverse("digital_id_update", args=[card.pk])).status_code,
            403,
        )
        self.client.force_login(self.admin)
        self.assertEqual(
            self.client.post(reverse("digital_id_update", args=[card.pk])).status_code,
            403,
        )
        self.client.force_login(self.super_admin)
        update_response = self.client.post(reverse("digital_id_update", args=[card.pk]))
        self.assertRedirects(
            update_response,
            reverse("digital_id_user_card", args=[self.student_user.pk]),
        )
        card.refresh_from_db()
        self.assertEqual(identity_for_card(card)["name"], "Aarav Updated")
        self.assertEqual((card.card_number, card.token, card.issued_at), original_card)
        update_log = ActivityLog.objects.get(action="digital_id.identity_updated")
        self.assertEqual(update_log.metadata["changed_fields"], ["name"])

        previous_session_id = self.session.pk
        self.session.is_current = False
        self.session.save(update_fields=["is_current", "current_key"])
        next_start = self.session.end_date + timedelta(days=1)
        next_session = AcademicSession.objects.create(
            name="2027-2028",
            start_date=next_start,
            end_date=next_start + timedelta(days=364),
            is_current=True,
        )
        self.client.force_login(self.student_user)
        renewal_page = self.client.get(reverse("digital_id_card"))
        self.assertContains(renewal_page, "Renew for current academic year")
        self.client.force_login(self.admin)
        self.client.post(reverse("student_edit", args=[self.student.pk]), student_data)

        cards = DigitalIDCard.objects.filter(user=self.student_user).order_by("issued_at")
        self.assertEqual(cards.count(), 2)
        self.assertEqual(cards.first().session_id, previous_session_id)
        self.assertIsNone(cards.first().revoked_at)
        self.assertEqual(cards.last().session_id, next_session.pk)

    def test_teacher_and_staff_profile_edits_preserve_issued_identity_snapshots(self):
        teacher_user = User.objects.create_user(
            username="auto-teacher",
            password="test-password-only",
            role=User.Role.TEACHER,
        )
        teacher_employee = Employee.objects.create(
            user=teacher_user,
            employee_id="ES-AUTO-T",
            first_name="Tara",
            last_name="Teacher",
            designation="Science teacher",
        )
        teacher = Teacher.objects.create(staff=teacher_employee)
        staff_user = User.objects.create_user(
            username="auto-staff",
            password="test-password-only",
            role=User.Role.STAFF,
        )
        staff_employee = Employee.objects.create(
            user=staff_user,
            employee_id="ES-AUTO-S",
            first_name="Sam",
            last_name="Staff",
            designation="Office staff",
        )
        self.client.force_login(self.admin)

        teacher_response = self.client.post(
            reverse("teacher_edit", args=[teacher.pk]),
            {
                "staff": teacher_employee.pk,
                "qualification": "",
                "specialization": "",
            },
        )
        self.assertRedirects(teacher_response, reverse("teachers"))
        staff_data = {
            "employee_id": staff_employee.employee_id,
            "first_name": staff_employee.first_name,
            "last_name": staff_employee.last_name,
            "email": "",
            "phone": "",
            "designation": staff_employee.designation,
            "department": "",
            "date_joined": staff_employee.date_joined.isoformat(),
            "is_active": "on",
        }
        staff_response = self.client.post(reverse("staff_edit", args=[staff_employee.pk]), staff_data)
        self.assertRedirects(staff_response, reverse("staff"))
        self.client.post(reverse("teacher_edit", args=[teacher.pk]), {
            "staff": teacher_employee.pk,
            "qualification": "",
            "specialization": "",
        })
        self.client.post(reverse("staff_edit", args=[staff_employee.pk]), staff_data)

        self.assertEqual(DigitalIDCard.objects.filter(user=teacher_user).count(), 1)
        self.assertEqual(DigitalIDCard.objects.filter(user=staff_user).count(), 1)
        teacher_card = DigitalIDCard.objects.get(user=teacher_user)
        staff_card = DigitalIDCard.objects.get(user=staff_user)
        self.assertEqual(identity_for_card(teacher_card)["name"], "Tara Teacher")
        self.assertEqual(identity_for_card(staff_card)["name"], "Sam Staff")

        teacher_employee_data = {
            "employee_id": teacher_employee.employee_id,
            "first_name": "Tara Updated",
            "last_name": teacher_employee.last_name,
            "email": "",
            "phone": "",
            "designation": teacher_employee.designation,
            "department": "",
            "date_joined": teacher_employee.date_joined.isoformat(),
            "is_active": "on",
        }
        staff_data["last_name"] = "Updated"
        self.client.post(reverse("staff_edit", args=[teacher_employee.pk]), teacher_employee_data)
        self.client.post(reverse("staff_edit", args=[staff_employee.pk]), staff_data)
        teacher_card.refresh_from_db()
        staff_card.refresh_from_db()

        self.assertEqual(identity_for_card(teacher_card)["name"], "Tara Teacher")
        self.assertEqual(identity_for_card(staff_card)["name"], "Sam Staff")

    def test_account_linking_auto_issues_only_for_complete_profiles(self):
        unlinked_student = Student.objects.create(
            admission_number="ES-AUTO-LINK",
            first_name="Linked",
            last_name="Student",
            grade="Grade 6",
            guardian_name="Guardian",
            guardian_phone="1234567890",
        )
        incomplete_user = User.objects.create_user(
            username="incomplete-student",
            password="test-password-only",
            role=User.Role.STUDENT,
        )
        incomplete_student = Student.objects.create(
            user=incomplete_user,
            admission_number="ES-INCOMPLETE",
            first_name="",
            last_name="Student",
            grade="Grade 6",
            guardian_name="Guardian",
            guardian_phone="1234567890",
        )
        card, created, reason = ensure_digital_id_for_profile(incomplete_student, issued_by=self.admin)
        self.assertIsNone(card)
        self.assertFalse(created)
        self.assertEqual(reason, "inactive_or_incomplete")

        self.client.force_login(self.admin)
        with patch("school.views.accounts.send_mail", return_value=1):
            response = self.client.post(
                reverse("account_create"),
                {
                    "username": "auto-linked-student",
                    "email": "auto-linked@school.test",
                    "first_name": "Linked",
                    "last_name": "Student",
                    "role": User.Role.STUDENT,
                    "is_active": "on",
                    "profile_type": "student",
                    "student_profile": unlinked_student.pk,
                },
            )
        self.assertRedirects(response, reverse("account_list"))
        user = User.objects.get(username="auto-linked-student")
        self.assertEqual(unlinked_student.__class__.objects.get(pk=unlinked_student.pk).user, user)
        self.assertEqual(DigitalIDCard.objects.filter(user=user).count(), 1)

    @override_settings(DIGITAL_ID_VERIFY_MAX_REQUESTS=2, DIGITAL_ID_VERIFY_WINDOW=30)
    def test_public_verification_and_photo_endpoints_are_rate_limited(self):
        invalid_url = reverse("digital_id_verify", args=["unrecognized-token"])
        first = self.client.get(invalid_url, REMOTE_ADDR="198.51.100.10")
        second = self.client.get(invalid_url, REMOTE_ADDR="198.51.100.10")
        limited = self.client.get(invalid_url, REMOTE_ADDR="198.51.100.10")

        self.assertEqual(first.status_code, 404)
        self.assertEqual(second.status_code, 404)
        self.assertEqual(limited.status_code, 429)
        self.assertIn("Retry-After", limited)
        self.assertContains(limited, "Too many verification requests", status_code=429)
        photo_limited = self.client.get(
            reverse("digital_id_photo", args=["unrecognized-token"]),
            REMOTE_ADDR="198.51.100.10",
        )
        self.assertEqual(photo_limited.status_code, 429)
        other_ip = self.client.get(invalid_url, REMOTE_ADDR="198.51.100.11")
        self.assertEqual(other_ip.status_code, 404)
