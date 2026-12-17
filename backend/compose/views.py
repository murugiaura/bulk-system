import secrets
import json
from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import DeliveryReportLog, Message, MessageRecipient

from .models import Message, MessageRecipient
from .services import create_message, dispatch_message, fail_message, message_report
from .tasks import send_message_task
from .validation import validate_send_request
from django.db import transaction

RecipientStatus = MessageRecipient.Status
def start_sending(message):
    """Hand a message to the background worker, or send it right now."""
    if settings.COMPOSE_SEND_IN_BACKGROUND:
        try:
            send_message_task.delay(message.id)  # a worker picks it up
        except Exception:
            fail_message(
                message,
                "Could not start the background sender. Is Redis running?",
                retryable=True,  # it never reached the provider, so retrying is safe
            )
    else:
        dispatch_message(message)  # send now, inside this request


class ComposePreviewView(APIView):
    """Checks a message and its recipients without sending anything."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        result = validate_send_request(request.data)
        return Response(
            {
                "is_valid": result["is_valid"],
                "errors": result["errors"],
                "summary": result["summary"],
            }
        )


class ComposeSendView(APIView):
    """Validates, saves and sends a message. Never reports success the provider didn't give."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        result = validate_send_request(request.data)
        if not result["is_valid"]:
            return Response(
                {"errors": result["errors"], "detail": next(iter(result["errors"].values()))},
                status=400,
            )

        message = create_message(request.user, request.data["message"], result)

        message = create_message(request.user, request.data["message"], result)
        start_sending(message)

        message.refresh_from_db()
        return Response(message_report(message), status=201)

        message.refresh_from_db()
        return Response(message_report(message), status=201)


class MessageReportView(APIView):
    """Current status of a message, for the progress screen."""

    permission_classes = [IsAuthenticated]

    def get(self, request, pk):
        message = get_object_or_404(Message, pk=pk)
        return Response(message_report(message))


# Africa's Talking delivery report statuses
DLR_DELIVERED = {"Success"}
DLR_FAILED = {"Failed", "Rejected", "Expired"}
# Anything else (Sent, Submitted, Buffered, AbsentSubscriber...) means "still on its way"

FINAL_STATUSES = {RecipientStatus.DELIVERED, RecipientStatus.FAILED}


class DeliveryReportView(APIView):
    """Called by Africa's Talking, not by our users, so no login is required.
    The secret token in the URL proves the request comes from someone we gave it to."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def post(self, request, token):
        expected = settings.AFRICASTALKING_CALLBACK_TOKEN
        if not expected or not secrets.compare_digest(token, expected):
            return Response(status=403)

        provider_id = request.data.get("id")
        report_status = request.data.get("status", "")
        if not provider_id:
            return Response(status=200)  # nothing to match; acknowledge anyway

        recipient = MessageRecipient.objects.filter(provider_message_id=provider_id).first()

        # Unknown message, or already final: acknowledge, but change nothing
        if recipient is None or recipient.status in FINAL_STATUSES:
            return Response(status=200)

        recipient.provider_status = report_status[:50]
        if report_status in DLR_DELIVERED:
            recipient.status = RecipientStatus.DELIVERED
            recipient.delivered_at = timezone.now()
        elif report_status in DLR_FAILED:
            recipient.status = RecipientStatus.FAILED
            recipient.failure_reason = (request.data.get("failureReason") or report_status)[:255]
        recipient.save()

        return Response(status=200)
    
    
class MessageRetryView(APIView):
    """Sends again to recipients the provider never accepted. Cannot create duplicates."""

    permission_classes = [IsAuthenticated]

    def post(self, request, pk):
        with transaction.atomic():
            # Lock the message so two quick clicks can't both start a retry
            message = get_object_or_404(Message.objects.select_for_update(), pk=pk)

            if message.status in (Message.Status.QUEUED, Message.Status.SENDING):
                return Response({"detail": "This message is still being sent."}, status=409)

            requeued = message.recipients.filter(
                status=RecipientStatus.FAILED, retryable=True
            ).update(
                status=RecipientStatus.QUEUED,
                retryable=False,
                failure_reason="",
                provider_status="",
                provider_status_code=None,
                provider_message_id=None,
                cost="",
                updated_at=timezone.now(),
            )
            if requeued == 0:
                return Response(
                    {"detail": "There are no recipients that can safely be retried."},
                    status=400,
                )

            message.status = Message.Status.QUEUED
            message.error = ""
            message.completed_at = None
            message.save(update_fields=["status", "error", "completed_at"])

        start_sending(message)
        message.refresh_from_db()
        return Response(message_report(message))  
    
 # ---------------------------------------------------------------
# Onfon delivery reports
# ---------------------------------------------------------------
ONFON_DELIVERED = {"delivered", "delivrd", "deliveredtoterminal"}
ONFON_FAILED = {"failed", "undelivered", "undeliv", "undeliverable", "rejected", "expired", "deleted"}


def _collect_params(request):
    """Fields from the address (?a=b) and from a POST body, whichever the provider uses."""
    params = request.query_params.dict()
    body = request.data
    if hasattr(body, "dict"):  # form data
        params.update(body.dict())
    elif isinstance(body, dict):  # JSON
        params.update(body)
    return params


def _field(params, *names):
    """Look a field up ignoring capitals, dashes and underscores (messageId, MessageId, message_id)."""
    simple = {str(k).lower().replace("-", "").replace("_", ""): v for k, v in params.items()}
    for name in names:
        value = simple.get(name)
        if value not in (None, ""):
            return str(value).strip()
    return ""


class OnfonDeliveryReportView(APIView):
    """Receives delivery reports from Onfon. Records everything, and only changes a
    recipient when the status clearly says delivered or failed."""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request, token):
        return self._handle(request, token)

    def post(self, request, token):
        return self._handle(request, token)

    def _handle(self, request, token):
        expected = getattr(settings, "ONFON_CALLBACK_TOKEN", "")
        if not expected or not secrets.compare_digest(token, expected):
            return Response(status=403)

        params = _collect_params(request)
        provider_id = _field(params, "messageid", "id")
        status_text = _field(params, "status", "dlrstatus").lower().replace(" ", "")
        reason = _field(params, "shortmessage", "failurereason", "errorcode", "errcode", "status")

        recipient = None
        if not provider_id:
            outcome = "no_message_id"
        else:
            recipient = MessageRecipient.objects.filter(provider_message_id=provider_id).first()
            if recipient is None:
                outcome = "unknown_message"
            elif recipient.status in FINAL_STATUSES:
                outcome = "already_final"
            elif status_text in ONFON_DELIVERED:
                recipient.status = RecipientStatus.DELIVERED
                recipient.delivered_at = timezone.now()
                recipient.provider_status = "Delivered"
                recipient.save()
                outcome = "delivered"
            elif status_text in ONFON_FAILED:
                recipient.status = RecipientStatus.FAILED
                recipient.provider_status = status_text[:50]
                recipient.failure_reason = (reason or "Not delivered")[:255]
                recipient.save()
                outcome = "failed"
            else:
                outcome = "unrecognised_status"  # logged below, nothing changed

        DeliveryReportLog.objects.create(
            provider="onfon",
            method=request.method,
            payload=json.dumps(params, default=str)[:5000],
            outcome=outcome,
            recipient=recipient,
        )
        return Response(status=200)  # always acknowledge, so the provider is never left waiting    