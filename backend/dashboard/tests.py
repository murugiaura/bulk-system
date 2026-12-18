from datetime import datetime, time, timedelta

from django.contrib.auth import get_user_model
from django.db import connection
from django.test import override_settings
from django.test.utils import CaptureQueriesContext
from django.utils import timezone
from rest_framework.test import APITestCase

from compose.models import Message, MessageRecipient
from contacts.models import Contact

URL = "/api/dashboard/"
RS = MessageRecipient.Status


class DashboardTestCase(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create(**{User.USERNAME_FIELD: "tester@example.com"})
        self.client.force_authenticate(user=self.user)

    def message(self, body="Hi", recipients=(), created=None):
        message = Message.objects.create(
            body=body, encoding="GSM-7", segments=1, status=Message.Status.COMPLETED,
            recipient_count=len(recipients), created_by=self.user,
        )
        for i, status in enumerate(recipients):
            MessageRecipient.objects.create(
                message=message, name=f"Person {i}",
                phone=f"+25470{message.id:04d}{i:04d}", status=status,
            )
        if created:  # created_at is automatic, so set it directly in the database
            Message.objects.filter(pk=message.pk).update(created_at=created)
        return message

    def get(self, **params):
        return self.client.get(URL, params)


class AccessAndRangeTests(DashboardTestCase):
    def test_requires_login(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.get().status_code, 401)

    def test_default_and_allowed_ranges(self):
        self.assertEqual(self.get().data["range_days"], 30)
        for days in (7, 30, 90):
            with self.subTest(days=days):
                data = self.get(days=days).data
                self.assertEqual(data["range_days"], days)
                self.assertEqual(len(data["activity"]), days)

    def test_other_ranges_are_rejected(self):
        for value in ("5", "0", "-7", "abc", "7.5"):
            with self.subTest(value=value):
                self.assertEqual(self.get(days=value).status_code, 400)


class ContactTotalsTests(DashboardTestCase):
    def test_totals_and_new_this_week(self):
        Contact.objects.create(name="A Person", phone="+254711000001")
        Contact.objects.create(name="B Person", phone="+254711000002", source=Contact.Source.IMPORTED)
        old = Contact.objects.create(name="C Person", phone="+254711000003")
        Contact.objects.filter(pk=old.pk).update(date_added=timezone.now() - timedelta(days=30))

        self.assertEqual(
            self.get().data["contacts"],
            {"total": 3, "manual": 2, "imported": 1, "new_last_7_days": 2},
        )

    def test_empty_system(self):
        data = self.get().data
        self.assertEqual(data["contacts"]["total"], 0)
        self.assertEqual(data["messages"]["count"], 0)
        self.assertIsNone(data["messages"]["delivery_rate"])
        self.assertEqual(data["recent_messages"], [])
        self.assertEqual(data["recent_contacts"], [])


class MessageTotalsTests(DashboardTestCase):
    def test_messages_outside_the_range_are_ignored(self):
        self.message("recent", [RS.DELIVERED, RS.FAILED])
        self.message("old", [RS.DELIVERED], created=timezone.now() - timedelta(days=45))

        in_30 = self.get(days=30).data["messages"]
        self.assertEqual(in_30["count"], 1)
        self.assertEqual(in_30["recipients"], 2)
        self.assertEqual(in_30["delivered"], 1)
        self.assertEqual(in_30["failed"], 1)
        self.assertEqual(in_30["delivery_rate"], 0.5)

        in_90 = self.get(days=90).data["messages"]
        self.assertEqual(in_90["count"], 2)
        self.assertEqual(in_90["recipients"], 3)

    def test_every_status_is_counted(self):
        self.message("A", [RS.DELIVERED, RS.SUBMITTED, RS.FAILED, RS.QUEUED])
        data = self.get().data["messages"]
        self.assertEqual(
            (data["delivered"], data["submitted"], data["failed"], data["queued"]), (1, 1, 1, 1)
        )


class ActivityTests(DashboardTestCase):
    def test_days_without_messages_are_zero(self):
        self.message("Today", [RS.DELIVERED, RS.DELIVERED, RS.DELIVERED])
        activity = self.get(days=7).data["activity"]

        self.assertEqual(activity[-1]["date"], timezone.localdate().isoformat())
        self.assertEqual(activity[-1], {
            "date": timezone.localdate().isoformat(), "messages": 1, "recipients": 3,
        })
        self.assertTrue(all(a["messages"] == 0 for a in activity[:-1]))
        # oldest first, one day apart
        dates = [a["date"] for a in activity]
        self.assertEqual(dates, sorted(dates))
        self.assertEqual(len(set(dates)), 7)

    def test_day_boundaries_follow_kenyan_time(self):
        midnight = timezone.make_aware(datetime.combine(timezone.localdate(), time.min))
        self.message("Just after midnight", [RS.DELIVERED], created=midnight + timedelta(minutes=30))
        self.message("Just before midnight", [RS.DELIVERED, RS.DELIVERED],
                     created=midnight - timedelta(minutes=30))

        activity = self.get(days=7).data["activity"]
        today, yesterday = activity[-1], activity[-2]
        self.assertEqual(today["recipients"], 1)
        self.assertEqual(yesterday["recipients"], 2)

    def test_several_messages_on_one_day_are_added_up(self):
        self.message("One", [RS.DELIVERED, RS.DELIVERED])
        self.message("Two", [RS.FAILED])
        today = self.get(days=7).data["activity"][-1]
        self.assertEqual((today["messages"], today["recipients"]), (2, 3))


class RecentListTests(DashboardTestCase):
    def test_five_newest_messages_first(self):
        for i in range(7):
            self.message(f"M{i}", [RS.DELIVERED])
        recent = self.get().data["recent_messages"]
        self.assertEqual(len(recent), 5)
        self.assertEqual([m["body"] for m in recent], ["M6", "M5", "M4", "M3", "M2"])
        self.assertEqual(recent[0]["counts"]["delivered"], 1)

    def test_five_newest_contacts_first(self):
        for i in range(7):
            Contact.objects.create(name=f"Person {i}", phone=f"+25471100000{i}")
        recent = self.get().data["recent_contacts"]
        self.assertEqual(len(recent), 5)
        self.assertEqual(recent[0]["name"], "Person 6")


class SystemStatusTests(DashboardTestCase):
    @override_settings(
        SMS_PROVIDER="africastalking", AFRICASTALKING_SANDBOX=True,
        AFRICASTALKING_CALLBACK_TOKEN="", AFRICASTALKING_SENDER_ID="",
        COMPOSE_SEND_IN_BACKGROUND=False,
    )
    def test_sandbox_without_extras(self):
        self.assertEqual(self.get().data["system"], {
            "provider": "africastalking", "provider_name": "Africa's Talking",
            "sandbox": True, "background_sending": False,
            "delivery_reports": False, "sender_id": False,
        })

    @override_settings(
        SMS_PROVIDER="africastalking", AFRICASTALKING_SANDBOX=False,
        AFRICASTALKING_CALLBACK_TOKEN="secret", AFRICASTALKING_SENDER_ID="CAMPAIGN",
        COMPOSE_SEND_IN_BACKGROUND=True,
    )
    def test_live_with_everything_configured(self):
        system = self.get().data["system"]
        self.assertFalse(system["sandbox"])
        self.assertTrue(system["background_sending"])
        self.assertTrue(system["delivery_reports"])
        self.assertTrue(system["sender_id"])

    @override_settings(SMS_PROVIDER="onfon", ONFON_SENDER_ID="CAMPAIGN")
    def test_onfon(self):
        system = self.get().data["system"]
        self.assertEqual(system["provider_name"], "Onfon Media")
        self.assertFalse(system["sandbox"])
        self.assertTrue(system["sender_id"])

    def test_no_secrets_are_ever_included(self):
        text = str(self.get().data["system"]).lower()
        for word in ("key", "token", "password", "secret"):
            self.assertNotIn(word, text.replace("delivery_reports", ""))


class QueryCountTests(DashboardTestCase):
    def queries(self):
        with CaptureQueriesContext(connection) as queries:
            response = self.get()
        self.assertEqual(response.status_code, 200)
        return len(queries)

    def test_number_of_queries_does_not_grow_with_the_data(self):
        for i in range(3):
            self.message(f"M{i}", [RS.DELIVERED, RS.FAILED])
            Contact.objects.create(name=f"Person {i}", phone=f"+25471100000{i}")
        few = self.queries()

        for i in range(3, 20):
            self.message(f"M{i}", [RS.DELIVERED, RS.FAILED])
            Contact.objects.create(name=f"Person {i}", phone=f"+2547110000{i:02d}")
        many = self.queries()

        self.assertEqual(few, many)
        
        
class EdgeCaseTests(DashboardTestCase):
    def test_message_without_recipients_has_no_delivery_rate(self):
        self.message("Empty", [])
        data = self.get().data["messages"]
        self.assertEqual(data["count"], 1)
        self.assertIsNone(data["delivery_rate"])  # nothing to measure, so not 0%

    def test_range_starts_at_midnight_of_the_first_day(self):
        first_day = timezone.localdate() - timedelta(days=6)  # a 7-day range
        start = timezone.make_aware(datetime.combine(first_day, time.min))
        self.message("Inside", [RS.DELIVERED], created=start + timedelta(minutes=1))
        self.message("Outside", [RS.DELIVERED], created=start - timedelta(minutes=1))

        data = self.get(days=7).data
        self.assertEqual(data["messages"]["count"], 1)
        self.assertEqual(data["activity"][0]["recipients"], 1)  # the first bar of the chart        