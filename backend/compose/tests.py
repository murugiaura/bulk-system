import csv
import io
from django.test import TestCase


# Create your tests here.
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APITestCase

from contacts.models import Contact

from .gateway import GatewayError
from .models import Message, MessageRecipient
from .sms import analyze_sms
from datetime import datetime, timezone as dt_timezone
from django.db import connection
from django.test.utils import CaptureQueriesContext

PREVIEW = "/api/compose/preview/"
SEND = "/api/compose/send/"
RS = MessageRecipient.Status


# ---------------------------------------------------------------
# Fake provider answers
# ---------------------------------------------------------------
def accepted(phone):
    return {
        "number": phone, "statusCode": 101, "status": "Success",
        "messageId": f"ATXid_{phone}", "cost": "KES 0.8000",
    }


def rejected(phone, code, status):
    return {"number": phone, "statusCode": code, "status": status, "messageId": "None", "cost": "0"}


def provider_accepts_all(phones, message):
    return [accepted(p) for p in phones], "Sent"


# ---------------------------------------------------------------
# 1. SMS length calculation
# ---------------------------------------------------------------
class SmsAnalysisTests(SimpleTestCase):
    def test_empty_message(self):
        self.assertEqual(analyze_sms("")["segments"], 0)

    def test_gsm_limits(self):
        cases = {160: 1, 161: 2, 306: 2, 307: 3}
        for length, segments in cases.items():
            with self.subTest(length=length):
                result = analyze_sms("a" * length)
                self.assertEqual(result["encoding"], "GSM-7")
                self.assertEqual(result["segments"], segments)

    def test_extension_character_counts_double(self):
        result = analyze_sms("a" * 159 + "{")  # 160 characters, 161 units
        self.assertEqual(result["encoding"], "GSM-7")
        self.assertEqual(result["units"], 161)
        self.assertEqual(result["segments"], 2)

    def test_unicode_limits(self):
        cases = {70: 1, 71: 2, 134: 2, 135: 3}
        for length, segments in cases.items():
            with self.subTest(length=length):
                result = analyze_sms("ç" * length)  # lowercase ç is not in GSM-7
                self.assertEqual(result["encoding"], "Unicode")
                self.assertEqual(result["segments"], segments)

    def test_emoji_forces_unicode_and_uses_two_units(self):
        result = analyze_sms("Hello 😊")
        self.assertEqual(result["encoding"], "Unicode")
        self.assertEqual(result["units"], 8)

    def test_emoji_is_never_split_between_parts(self):
        # 134 units in total, but the emoji can't straddle two parts,
        # so a third part is needed. (Plain division would wrongly say 2.)
        result = analyze_sms("ç" * 66 + "😊" + "ç" * 66)
        self.assertEqual(result["units"], 134)
        self.assertEqual(result["segments"], 3)


# ---------------------------------------------------------------
# Shared setup
# ---------------------------------------------------------------
class ComposeApiTestCase(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.user = User.objects.create(**{User.USERNAME_FIELD: "tester@example.com"})
        self.client.force_authenticate(user=self.user)

    def contact(self, name, phone):
        return Contact.objects.create(name=name, phone=phone)

    def two_contacts(self):
        return [
            self.contact("Jane Wanjiku", "+254712345678"),
            self.contact("Peter Otieno", "+254723456789"),
        ]


# ---------------------------------------------------------------
# 2. Validation (the preview endpoint)
# ---------------------------------------------------------------
class PreviewTests(ComposeApiTestCase):
    def preview(self, **data):
        return self.client.post(PREVIEW, data, format="json").data

    def test_requires_login(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.post(PREVIEW, {}, format="json").status_code, 401)

    def test_no_recipients(self):
        result = self.preview(contact_ids=[], message="Hello")
        self.assertFalse(result["is_valid"])
        self.assertIn("recipients", result["errors"])

    def test_empty_and_blank_message(self):
        ids = [c.id for c in self.two_contacts()]
        for text in ["", "   ", "\n\n"]:
            with self.subTest(text=repr(text)):
                result = self.preview(contact_ids=ids, message=text)
                self.assertFalse(result["is_valid"])
                self.assertIn("message", result["errors"])

    def test_message_length_limit(self):
        ids = [c.id for c in self.two_contacts()]
        ok = self.preview(contact_ids=ids, message="a" * 918)  # exactly 6 parts
        self.assertTrue(ok["is_valid"])
        too_long = self.preview(contact_ids=ids, message="a" * 919)  # 7 parts
        self.assertFalse(too_long["is_valid"])
        self.assertIn("maximum", too_long["errors"]["message"])

    def test_valid_request_summary(self):
        ids = [c.id for c in self.two_contacts()]
        result = self.preview(contact_ids=ids, message="a" * 161)
        self.assertTrue(result["is_valid"])
        self.assertEqual(result["summary"]["recipient_count"], 2)
        self.assertEqual(result["summary"]["segments"], 2)
        self.assertEqual(result["summary"]["total_units"], 4)

    def test_all_contacts(self):
        self.two_contacts()
        result = self.preview(all_contacts=True, message="Hello")
        self.assertEqual(result["summary"]["recipient_count"], 2)

    def test_deleted_contact_is_reported_and_skipped(self):
        jane, _ = self.two_contacts()
        result = self.preview(contact_ids=[jane.id, 99999], message="Hello")
        self.assertTrue(result["is_valid"])
        self.assertEqual(result["summary"]["recipient_count"], 1)
        self.assertEqual(result["summary"]["missing_count"], 1)

    def test_invalid_stored_phone_is_skipped(self):
        jane, _ = self.two_contacts()
        bad = self.contact("Bad Number", "12345")
        result = self.preview(contact_ids=[jane.id, bad.id], message="Hello")
        self.assertEqual(result["summary"]["recipient_count"], 1)
        self.assertEqual(result["summary"]["invalid_count"], 1)

    def test_only_invalid_numbers_is_an_error(self):
        bad = self.contact("Bad Number", "12345")
        result = self.preview(contact_ids=[bad.id], message="Hello")
        self.assertFalse(result["is_valid"])

    def test_malformed_recipients(self):
        result = self.preview(contact_ids="not a list", message="Hello")
        self.assertFalse(result["is_valid"])


# ---------------------------------------------------------------
# 3. Sending, with a fake provider
# ---------------------------------------------------------------
@override_settings(COMPOSE_SEND_IN_BACKGROUND=False)  # tests must not depend on your .env
@patch("compose.services.send_sms")
class SendTests(ComposeApiTestCase):
    def send(self, contacts, message="Hello campaign"):
        return self.client.post(
            SEND, {"contact_ids": [c.id for c in contacts], "message": message}, format="json"
        )

    def test_successful_send(self, send_sms):
        send_sms.side_effect = provider_accepts_all
        contacts = self.two_contacts()

        response = self.send(contacts)

        self.assertEqual(response.status_code, 201)
        message = Message.objects.get()
        self.assertEqual(message.status, Message.Status.COMPLETED)
        self.assertEqual(message.created_by, self.user)
        self.assertEqual(response.data["counts"]["submitted"], 2)
        recipient = message.recipients.get(phone="+254712345678")
        self.assertEqual(recipient.status, RS.SUBMITTED)
        self.assertEqual(recipient.provider_message_id, "ATXid_+254712345678")
        self.assertEqual(recipient.cost, "KES 0.8000")

    def test_provider_receives_normalized_numbers_and_exact_text(self, send_sms):
        send_sms.side_effect = provider_accepts_all
        self.send(self.two_contacts(), message="Karibu sana")
        phones, text = send_sms.call_args.args
        self.assertEqual(sorted(phones), ["+254712345678", "+254723456789"])
        self.assertEqual(text, "Karibu sana")

    def test_invalid_request_sends_nothing_and_saves_nothing(self, send_sms):
        response = self.send(self.two_contacts(), message="   ")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Message.objects.count(), 0)
        send_sms.assert_not_called()

    def test_one_number_rejected(self, send_sms):
        def provider(phones, message):
            return [
                rejected(p, 403, "InvalidPhoneNumber") if p == "+254723456789" else accepted(p)
                for p in phones
            ], "Sent to 1/2"

        send_sms.side_effect = provider
        self.send(self.two_contacts())

        self.assertEqual(Message.objects.get().status, Message.Status.COMPLETED)
        bad = MessageRecipient.objects.get(phone="+254723456789")
        self.assertEqual(bad.status, RS.FAILED)
        self.assertEqual(bad.failure_reason, "Invalid phone number")
        self.assertEqual(MessageRecipient.objects.get(phone="+254712345678").status, RS.SUBMITTED)

    def test_everyone_blocked(self, send_sms):
        send_sms.side_effect = lambda phones, m: (
            [rejected(p, 406, "UserInBlacklist") for p in phones], "Sent to 0/2"
        )
        response = self.send(self.two_contacts())

        self.assertEqual(Message.objects.get().status, Message.Status.FAILED)
        self.assertEqual(response.data["counts"]["failed"], 2)
        self.assertEqual(response.data["failure_summary"][0]["count"], 2)
        self.assertIn("blocked", response.data["failure_summary"][0]["reason"])

    def test_insufficient_balance_stops_further_batches(self, send_sms):
        send_sms.side_effect = lambda phones, m: (
            [rejected(p, 405, "InsufficientBalance") for p in phones], "Sent to 0"
        )
        contacts = [self.contact(f"Person {i}", f"+2547000000{i:02d}") for i in range(5)]

        with patch("compose.services.BATCH_SIZE", 2):
            response = self.send(contacts)

        self.assertEqual(send_sms.call_count, 1)  # the other batches were never tried
        self.assertEqual(response.data["counts"]["failed"], 5)
        self.assertEqual(Message.objects.get().error, "Insufficient SMS balance")
        self.assertEqual(Message.objects.get().status, Message.Status.FAILED)

    def test_provider_unreachable(self, send_sms):
        send_sms.side_effect = GatewayError("Could not reach Africa's Talking: boom")
        response = self.send(self.two_contacts())

        self.assertEqual(Message.objects.get().status, Message.Status.FAILED)
        self.assertEqual(response.data["counts"]["failed"], 2)
        self.assertIn("boom", response.data["error"])

    def test_number_missing_from_provider_response_is_failed(self, send_sms):
        send_sms.side_effect = lambda phones, m: ([accepted(phones[0])], "Sent to 1/2")
        self.send(self.two_contacts())
        counts = {r.status for r in MessageRecipient.objects.all()}
        self.assertEqual(counts, {RS.SUBMITTED, RS.FAILED})

    def test_batches_are_used(self, send_sms):
        send_sms.side_effect = provider_accepts_all
        contacts = [self.contact(f"Person {i}", f"+2547000000{i:02d}") for i in range(5)]
        with patch("compose.services.BATCH_SIZE", 2):
            self.send(contacts)
        self.assertEqual(send_sms.call_count, 3)  # 2 + 2 + 1

    @override_settings(COMPOSE_SEND_IN_BACKGROUND=True)
    def test_background_mode_queues_the_message(self, send_sms):
        with patch("compose.views.send_message_task.delay") as delay:
            response = self.send(self.two_contacts())

        delay.assert_called_once()
        send_sms.assert_not_called()  # the worker will do it, not this request
        self.assertEqual(response.data["status"], "queued")
        self.assertEqual(response.data["counts"]["queued"], 2)

    @override_settings(COMPOSE_SEND_IN_BACKGROUND=True)
    def test_background_mode_with_redis_down(self, send_sms):
        with patch("compose.views.send_message_task.delay", side_effect=Exception("redis down")):
            response = self.send(self.two_contacts())

        self.assertEqual(response.data["status"], "failed")
        self.assertIn("Redis", response.data["error"])
        self.assertEqual(response.data["counts"]["failed"], 2)


# ---------------------------------------------------------------
# 4. Message status endpoint
# ---------------------------------------------------------------
class MessageReportTests(ComposeApiTestCase):
    def test_report_and_unknown_message(self):
        message = Message.objects.create(body="Hi", encoding="GSM-7", segments=1, recipient_count=1)
        MessageRecipient.objects.create(message=message, name="Jane", phone="+254712345678")

        ok = self.client.get(f"/api/compose/messages/{message.id}/")
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.data["counts"]["queued"], 1)
        self.assertEqual(ok.data["processed"], 0)

        self.assertEqual(self.client.get("/api/compose/messages/99999/").status_code, 404)


# ---------------------------------------------------------------
# 5. Delivery reports from the provider
# ---------------------------------------------------------------
@override_settings(AFRICASTALKING_CALLBACK_TOKEN="secret-token")
class DeliveryReportTests(ComposeApiTestCase):
    URL = "/api/compose/delivery-reports/secret-token/"

    def setUp(self):
        super().setUp()
        self.client.force_authenticate(user=None)  # the provider has no login
        message = Message.objects.create(body="Hi", encoding="GSM-7", segments=1, recipient_count=1)
        self.recipient = MessageRecipient.objects.create(
            message=message, name="Jane", phone="+254712345678",
            status=RS.SUBMITTED, provider_message_id="ATXid_1",
        )

    def report(self, url=None, **data):
        return self.client.post(url or self.URL, data)

    def test_success_marks_delivered(self):
        self.assertEqual(self.report(id="ATXid_1", status="Success").status_code, 200)
        self.recipient.refresh_from_db()
        self.assertEqual(self.recipient.status, RS.DELIVERED)
        self.assertIsNotNone(self.recipient.delivered_at)

    def test_failure_records_the_reason(self):
        self.report(id="ATXid_1", status="Failed", failureReason="DeliveryFailure")
        self.recipient.refresh_from_db()
        self.assertEqual(self.recipient.status, RS.FAILED)
        self.assertEqual(self.recipient.failure_reason, "DeliveryFailure")

    def test_in_progress_status_changes_nothing_important(self):
        self.report(id="ATXid_1", status="Buffered")
        self.recipient.refresh_from_db()
        self.assertEqual(self.recipient.status, RS.SUBMITTED)
        self.assertEqual(self.recipient.provider_status, "Buffered")

    def test_wrong_token_is_rejected(self):
        response = self.report(url="/api/compose/delivery-reports/wrong/", id="ATXid_1", status="Success")
        self.assertEqual(response.status_code, 403)
        self.recipient.refresh_from_db()
        self.assertEqual(self.recipient.status, RS.SUBMITTED)

    @override_settings(AFRICASTALKING_CALLBACK_TOKEN="")
    def test_endpoint_is_closed_when_no_token_is_configured(self):
        response = self.report(url="/api/compose/delivery-reports/anything/", id="ATXid_1", status="Success")
        self.assertEqual(response.status_code, 403)

    def test_unknown_message_is_acknowledged(self):
        self.assertEqual(self.report(id="ATXid_unknown", status="Success").status_code, 200)

    def test_final_status_is_never_overwritten(self):
        self.report(id="ATXid_1", status="Success")
        self.report(id="ATXid_1", status="Failed", failureReason="Late")
        self.recipient.refresh_from_db()
        self.assertEqual(self.recipient.status, RS.DELIVERED)
        
# ---------------------------------------------------------------
# 7. Message history
# ---------------------------------------------------------------
HISTORY = "/api/compose/history/"


class HistoryTests(ComposeApiTestCase):
    def message(self, body, status=Message.Status.COMPLETED, recipients=(), created=None):
        message = Message.objects.create(
            body=body, encoding="GSM-7", segments=1, status=status,
            recipient_count=len(recipients), created_by=self.user,
        )
        for i, recipient_status in enumerate(recipients):
            MessageRecipient.objects.create(
                message=message, name=f"Person {i}",
                phone=f"+25470000{message.id:02d}{i:02d}", status=recipient_status,
            )
        if created:  # created_at is automatic, so set it directly in the database
            Message.objects.filter(pk=message.pk).update(created_at=created)
        return message

    def test_requires_login(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(HISTORY).status_code, 401)
        self.assertEqual(self.client.get(f"{HISTORY}summary/").status_code, 401)

    def test_newest_first_with_counts_and_sender(self):
        self.message("Old one", recipients=[RS.DELIVERED, RS.FAILED],
                     created=datetime(2026, 12, 1, 10, 0, tzinfo=dt_timezone.utc))
        self.message("New one", recipients=[RS.DELIVERED, RS.DELIVERED, RS.SUBMITTED, RS.QUEUED])

        data = self.client.get(HISTORY).data
        self.assertEqual(data["count"], 2)
        first = data["results"][0]
        self.assertEqual(first["body"], "New one")
        self.assertEqual(first["counts"], {"delivered": 2, "submitted": 1, "failed": 0, "queued": 1})
        self.assertEqual(first["sent_by"], "tester@example.com")

    def test_search_in_message_text(self):
        self.message("Community meeting on Saturday")
        self.message("Voter registration reminder")
        data = self.client.get(HISTORY, {"search": "MEETING"}).data
        self.assertEqual(data["count"], 1)

    def test_status_filter(self):
        self.message("A", status=Message.Status.COMPLETED)
        self.message("B", status=Message.Status.FAILED)
        self.assertEqual(self.client.get(HISTORY, {"status": "failed"}).data["count"], 1)
        self.assertEqual(self.client.get(HISTORY, {"status": "nonsense"}).data["count"], 2)  # ignored

    def test_date_filter_uses_kenyan_time(self):
        # 22:30 UTC on 9 December is 01:30 on 10 December in Nairobi
        self.message("Late night", created=datetime(2026, 12, 9, 22, 30, tzinfo=dt_timezone.utc))
        on_10 = self.client.get(HISTORY, {"date_from": "2026-12-10", "date_to": "2026-12-10"}).data
        on_9 = self.client.get(HISTORY, {"date_from": "2026-12-09", "date_to": "2026-12-09"}).data
        self.assertEqual(on_10["count"], 1)
        self.assertEqual(on_9["count"], 0)

    def test_bad_dates_are_rejected(self):
        self.assertEqual(self.client.get(HISTORY, {"date_from": "10/12/2026"}).status_code, 400)
        response = self.client.get(HISTORY, {"date_from": "2026-12-10", "date_to": "2026-12-01"})
        self.assertEqual(response.status_code, 400)

    def test_pagination(self):
        for i in range(12):
            self.message(f"Message {i}")
        page1 = self.client.get(HISTORY).data
        page2 = self.client.get(HISTORY, {"page": 2}).data
        self.assertEqual(page1["count"], 12)
        self.assertEqual(len(page1["results"]), 10)
        self.assertEqual(len(page2["results"]), 2)

    def test_summary_totals(self):
        self.message("A", recipients=[RS.DELIVERED, RS.DELIVERED, RS.FAILED])
        self.message("B", recipients=[RS.SUBMITTED, RS.QUEUED])
        data = self.client.get(f"{HISTORY}summary/").data
        self.assertEqual(
            data,
            {"messages": 2, "recipients": 5, "delivered": 2, "submitted": 1, "failed": 1, "queued": 1},
        )

    def test_summary_follows_the_same_filters(self):
        self.message("Old", recipients=[RS.FAILED, RS.FAILED],
                     created=datetime(2026, 11, 1, 10, 0, tzinfo=dt_timezone.utc))
        self.message("New", recipients=[RS.DELIVERED])
        data = self.client.get(f"{HISTORY}summary/", {"date_from": "2026-12-01"}).data
        self.assertEqual(data["messages"], 1)
        self.assertEqual(data["delivered"], 1)
        self.assertEqual(data["failed"], 0)     
        
class HistoryDetailTests(ComposeApiTestCase):
    def setUp(self):
        super().setUp()
        self.message = Message.objects.create(
            body="Full text of the message", encoding="GSM-7", segments=1,
            status=Message.Status.COMPLETED, recipient_count=4, created_by=self.user,
        )

        def add(name, phone, status, reason=""):
            return MessageRecipient.objects.create(
                message=self.message, name=name, phone=phone, status=status, failure_reason=reason
            )

        add("Jane Wanjiku", "+254722111333", RS.DELIVERED)
        add("Peter Otieno", "+254733222444", RS.FAILED, "Recipient has blocked messages")
        add("Mary Akinyi", "+254744333555", RS.FAILED, "Recipient has blocked messages")
        add("John Kamau", "+254755444666", RS.SUBMITTED)
        self.url = f"/api/compose/history/{self.message.id}/"

    def test_requires_login(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(self.url).status_code, 401)
        self.assertEqual(self.client.get(f"{self.url}recipients/").status_code, 401)

    def test_detail(self):
        data = self.client.get(self.url).data
        self.assertEqual(data["body"], "Full text of the message")
        self.assertEqual(data["counts"], {"delivered": 1, "submitted": 1, "failed": 2, "queued": 0})
        self.assertEqual(
            data["failure_summary"],
            [{"reason": "Recipient has blocked messages", "count": 2}],
        )

    def test_unknown_message(self):
        self.assertEqual(self.client.get("/api/compose/history/99999/").status_code, 404)
        self.assertEqual(self.client.get("/api/compose/history/99999/recipients/").status_code, 404)

    def test_recipients_are_listed_by_name(self):
        data = self.client.get(f"{self.url}recipients/").data
        self.assertEqual(data["count"], 4)
        self.assertEqual(data["results"][0]["name"], "Jane Wanjiku")

    def test_recipient_status_filter(self):
        data = self.client.get(f"{self.url}recipients/", {"status": "failed"}).data
        self.assertEqual(data["count"], 2)
        ignored = self.client.get(f"{self.url}recipients/", {"status": "nonsense"}).data
        self.assertEqual(ignored["count"], 4)

    def test_recipient_search_by_name_and_phone_in_any_format(self):
        by_name = self.client.get(f"{self.url}recipients/", {"search": "peter"}).data
        self.assertEqual(by_name["count"], 1)
        for query in ["0722111333", "254722111333", "+254 722 111 333"]:
            with self.subTest(query=query):
                data = self.client.get(f"{self.url}recipients/", {"search": query}).data
                self.assertEqual(data["count"], 1)
                self.assertEqual(data["results"][0]["name"], "Jane Wanjiku")

    def test_recipients_are_paginated(self):
        for i in range(25):
            MessageRecipient.objects.create(
                message=self.message, name=f"Extra {i:02d}", phone=f"+2547660000{i:02d}"
            )
        page1 = self.client.get(f"{self.url}recipients/").data
        page2 = self.client.get(f"{self.url}recipients/", {"page": 2}).data
        self.assertEqual(page1["count"], 29)
        self.assertEqual(len(page1["results"]), 20)
        self.assertEqual(len(page2["results"]), 9)

    def test_only_this_messages_recipients(self):
        other = Message.objects.create(body="Other", encoding="GSM-7", segments=1, recipient_count=1)
        MessageRecipient.objects.create(message=other, name="Someone Else", phone="+254700999888")
        data = self.client.get(f"{self.url}recipients/").data
        self.assertEqual(data["count"], 4)  
        
 # ---------------------------------------------------------------
# 8. CSV report
# ---------------------------------------------------------------
class ExportTests(ComposeApiTestCase):
    def setUp(self):
        super().setUp()
        self.message = Message.objects.create(
            body="Hi", encoding="GSM-7", segments=1, recipient_count=3, created_by=self.user
        )

        def add(name, phone, status, reason=""):
            MessageRecipient.objects.create(
                message=self.message, name=name, phone=phone, status=status, failure_reason=reason
            )

        add("Jane Wanjiku", "+254722111333", RS.DELIVERED)
        add('=HYPERLINK("http://evil.test")', "+254733222444", RS.FAILED, "Recipient has blocked messages")
        add("Mary Akinyi", "+254744333555", RS.SUBMITTED)
        self.url = f"/api/compose/history/{self.message.id}/export/"

    def rows(self, response):
        text = b"".join(response.streaming_content).decode("utf-8-sig")
        return list(csv.reader(io.StringIO(text)))

    def test_requires_login(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(self.url).status_code, 401)

    def test_unknown_message(self):
        self.assertEqual(self.client.get("/api/compose/history/99999/export/").status_code, 404)

    def test_file_headers_and_content(self):
        response = self.client.get(self.url)
        self.assertTrue(response["Content-Type"].startswith("text/csv"))
        self.assertIn(f"message-{self.message.id}-recipients.csv", response["Content-Disposition"])
        rows = self.rows(response)
        self.assertEqual(rows[0][:3], ["Name", "Phone", "Status"])
        self.assertEqual(len(rows), 4)  # header + 3 recipients

    def test_formulas_are_defused(self):
        rows = self.rows(self.client.get(self.url))
        evil = [r for r in rows if r[1] == "+254733222444"][0]
        self.assertTrue(evil[0].startswith("'="))
        self.assertEqual(evil[3], "Recipient has blocked messages")

    def test_filters_apply_to_the_export(self):
        failed = self.rows(self.client.get(self.url, {"status": "failed"}))
        self.assertEqual(len(failed), 2)  # header + 1
        searched = self.rows(self.client.get(self.url, {"search": "0722111333"}))
        self.assertEqual(len(searched), 2)
        self.assertEqual(searched[1][0], "Jane Wanjiku")


# ---------------------------------------------------------------
# 9. Retrying recipients that were never sent
# ---------------------------------------------------------------
@override_settings(COMPOSE_SEND_IN_BACKGROUND=False)
@patch("compose.services.send_sms")
class RetryTests(ComposeApiTestCase):
    def send_to(self, contacts):
        return self.client.post(
            SEND, {"contact_ids": [c.id for c in contacts], "message": "Hello"}, format="json"
        )

    def retry_url(self, message):
        return f"/api/compose/history/{message.id}/retry/"

    def test_retry_after_credit_ran_out(self, send_sms):
        send_sms.side_effect = lambda phones, m: (
            [rejected(p, 405, "InsufficientBalance") for p in phones], ""
        )
        self.send_to([self.contact("Jane Wanjiku", "+254712345678"),
                      self.contact("Peter Otieno", "+254723456789")])
        message = Message.objects.get()
        self.assertEqual(message.status, Message.Status.FAILED)
        detail = self.client.get(f"/api/compose/history/{message.id}/").data
        self.assertEqual(detail["retryable_count"], 2)

        send_sms.side_effect = provider_accepts_all  # credit topped up
        response = self.client.post(self.retry_url(message))

        self.assertEqual(response.status_code, 200)
        message.refresh_from_db()
        self.assertEqual(message.status, Message.Status.COMPLETED)
        self.assertEqual(message.error, "")
        self.assertEqual(response.data["counts"]["submitted"], 2)
        self.assertEqual(message.recipients.filter(retryable=True).count(), 0)

    def test_blocked_numbers_are_never_retried(self, send_sms):
        send_sms.side_effect = lambda phones, m: (
            [rejected(p, 406, "UserInBlacklist") for p in phones], ""
        )
        self.send_to([self.contact("Jane Wanjiku", "+254712345678")])
        calls = send_sms.call_count

        response = self.client.post(self.retry_url(Message.objects.get()))

        self.assertEqual(response.status_code, 400)
        self.assertEqual(send_sms.call_count, calls)  # nothing was sent

    def test_only_never_sent_recipients_are_retried(self, send_sms):
        message = Message.objects.create(
            body="Hi", encoding="GSM-7", segments=1, recipient_count=3,
            status=Message.Status.COMPLETED, created_by=self.user,
        )

        def add(name, phone, status, retryable=False):
            return MessageRecipient.objects.create(
                message=message, name=name, phone=phone, status=status,
                failure_reason="x" if status == RS.FAILED else "", retryable=retryable,
            )

        unsent = add("Unsent", "+254700000001", RS.FAILED, retryable=True)
        blocked = add("Blocked", "+254700000002", RS.FAILED)
        delivered = add("Delivered", "+254700000003", RS.DELIVERED)
        send_sms.side_effect = provider_accepts_all

        self.client.post(self.retry_url(message))

        self.assertEqual(send_sms.call_args.args[0], ["+254700000001"])
        for recipient in (unsent, blocked, delivered):
            recipient.refresh_from_db()
        self.assertEqual(unsent.status, RS.SUBMITTED)
        self.assertEqual(blocked.status, RS.FAILED)
        self.assertEqual(delivered.status, RS.DELIVERED)

    def test_second_click_cannot_send_twice(self, send_sms):
        send_sms.side_effect = lambda phones, m: (
            [rejected(p, 405, "InsufficientBalance") for p in phones], ""
        )
        self.send_to([self.contact("Jane Wanjiku", "+254712345678")])
        message = Message.objects.get()

        send_sms.side_effect = provider_accepts_all
        first = self.client.post(self.retry_url(message))
        second = self.client.post(self.retry_url(message))

        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 400)
        self.assertEqual(send_sms.call_count, 2)  # the original send + one retry

    def test_cannot_retry_while_sending(self, send_sms):
        message = Message.objects.create(
            body="Hi", encoding="GSM-7", segments=1, recipient_count=1,
            status=Message.Status.SENDING, created_by=self.user,
        )
        MessageRecipient.objects.create(
            message=message, name="Jane", phone="+254712345678",
            status=RS.FAILED, retryable=True,
        )
        response = self.client.post(self.retry_url(message))
        self.assertEqual(response.status_code, 409)
        send_sms.assert_not_called()

    def test_unknown_message_and_login(self, send_sms):
        self.assertEqual(self.client.post("/api/compose/history/99999/retry/").status_code, 404)
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.post("/api/compose/history/1/retry/").status_code, 401)

    @override_settings(COMPOSE_SEND_IN_BACKGROUND=True)
    def test_retry_in_background_mode_queues_it(self, send_sms):
        message = Message.objects.create(
            body="Hi", encoding="GSM-7", segments=1, recipient_count=1,
            status=Message.Status.FAILED, created_by=self.user,
        )
        MessageRecipient.objects.create(
            message=message, name="Jane", phone="+254712345678",
            status=RS.FAILED, retryable=True,
        )
        with patch("compose.views.send_message_task.delay") as delay:
            response = self.client.post(self.retry_url(message))

        delay.assert_called_once()
        send_sms.assert_not_called()
        self.assertEqual(response.data["status"], "queued")
        self.assertEqual(response.data["counts"]["queued"], 1)   
        
 # ---------------------------------------------------------------
# 10. Performance: the number of queries must not grow with the data
# ---------------------------------------------------------------
class QueryCountTests(ComposeApiTestCase):
    def make_messages(self, how_many):
        for i in range(how_many):
            message = Message.objects.create(
                body=f"Message {i}", encoding="GSM-7", segments=1,
                recipient_count=3, created_by=self.user,
            )
            for j in range(3):
                MessageRecipient.objects.create(
                    message=message, name=f"Person {j}",
                    phone=f"+2547{i:03d}{j:05d}", status=RS.DELIVERED,
                )

    def queries_for(self, url):
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        return len(queries)

    def test_history_list_does_not_ask_one_question_per_message(self):
        self.make_messages(3)
        few = self.queries_for("/api/compose/history/")
        self.make_messages(7)  # now 10 messages, a full page
        many = self.queries_for("/api/compose/history/")
        self.assertEqual(few, many)

    def test_summary_uses_a_fixed_number_of_queries(self):
        self.make_messages(2)
        few = self.queries_for("/api/compose/history/summary/")
        self.make_messages(8)
        many = self.queries_for("/api/compose/history/summary/")
        self.assertEqual(few, many)


# ---------------------------------------------------------------
# 11. The whole journey, from sending to the report
# ---------------------------------------------------------------
@override_settings(COMPOSE_SEND_IN_BACKGROUND=False, AFRICASTALKING_CALLBACK_TOKEN="secret-token")
@patch("compose.services.send_sms")
class EndToEndTests(ComposeApiTestCase):
    def test_send_review_confirm_delivery_and_download(self, send_sms):
        send_sms.side_effect = provider_accepts_all
        jane = self.contact("Jane Wanjiku", "+254712345678")
        peter = self.contact("Peter Otieno", "+254723456789")
        body = {"contact_ids": [jane.id, peter.id], "message": "Karibu sana"}

        # 1. The server checks the message, then sends it
        preview = self.client.post(PREVIEW, body, format="json")
        self.assertTrue(preview.data["is_valid"])
        sent = self.client.post(SEND, body, format="json")
        self.assertEqual(sent.status_code, 201)
        message_id = sent.data["id"]

        # 2. It appears in the history, and in the totals
        history = self.client.get("/api/compose/history/").data
        self.assertEqual(history["results"][0]["id"], message_id)
        self.assertEqual(history["results"][0]["counts"]["submitted"], 2)
        totals = self.client.get("/api/compose/history/summary/").data
        self.assertEqual(
            (totals["messages"], totals["recipients"], totals["delivered"]), (1, 2, 0)
        )

        # 3. The provider reports that Jane's phone received it (no login, secret token)
        self.client.force_authenticate(user=None)
        report = self.client.post(
            "/api/compose/delivery-reports/secret-token/",
            {"id": "ATXid_+254712345678", "status": "Success"},
        )
        self.assertEqual(report.status_code, 200)
        self.client.force_authenticate(user=self.user)

        # 4. The detail page now shows one delivered and one waiting for confirmation
        detail = self.client.get(f"/api/compose/history/{message_id}/").data
        self.assertEqual(detail["counts"], {"delivered": 1, "submitted": 1, "failed": 0, "queued": 0})
        self.assertEqual(detail["retryable_count"], 0)

        failed_only = self.client.get(
            f"/api/compose/history/{message_id}/recipients/", {"status": "delivered"}
        ).data
        self.assertEqual([r["name"] for r in failed_only["results"]], ["Jane Wanjiku"])

        # 5. The CSV report agrees
        export = self.client.get(f"/api/compose/history/{message_id}/export/")
        text = b"".join(export.streaming_content).decode("utf-8-sig")
        rows = {r[0]: r[2] for r in csv.reader(io.StringIO(text))}
        self.assertEqual(rows["Jane Wanjiku"], "delivered")
        self.assertEqual(rows["Peter Otieno"], "submitted")

        # 6. Nothing was sent a second time along the way
        self.assertEqual(send_sms.call_count, 1)                    