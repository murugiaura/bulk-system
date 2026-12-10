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