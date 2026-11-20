from datetime import date, timedelta

from django.core.exceptions import ValidationError
from django.test import TestCase
from django.utils import timezone

from school.models import User

from .models import Event, Notice, Notification


class CommunicationModelTests(TestCase):
    def test_notice_cannot_target_role_and_section_at_once(self):
        from apps.academics.models import AcademicSession, ClassRoom, Section

        session = AcademicSession.objects.create(
            name="2026-27",
            start_date=date(2026, 4, 1),
            end_date=date(2027, 3, 31),
        )
        section = Section.objects.create(
            classroom=ClassRoom.objects.create(session=session, name="Grade 8"),
            name="A",
        )
        notice = Notice(
            title="Schedule update",
            body="The schedule has changed.",
            target_role=User.Role.PARENT,
            section=section,
            created_by=User.objects.create_user(username="school-admin", role=User.Role.SCHOOL_ADMIN),
        )

        with self.assertRaises(ValidationError):
            notice.full_clean()

    def test_event_and_notification_relationships(self):
        recipient = User.objects.create_user(username="notice-parent", role=User.Role.PARENT)
        starts_at = timezone.now() + timedelta(days=1)
        event = Event.objects.create(
            title="Science fair",
            starts_at=starts_at,
            ends_at=starts_at + timedelta(hours=2),
        )
        notification = Notification.objects.create(
            recipient=recipient,
            event=event,
            message="A new event is available.",
        )

        self.assertEqual(notification.event, event)
        self.assertIsNone(notification.read_at)
