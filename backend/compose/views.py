import secrets

from django.conf import settings
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Message, MessageRecipient
from .services import create_message, dispatch_message, fail_message, message_report
from .tasks import send_message_task
from .validation import validate_send_request

RecipientStatus = MessageRecipient.Status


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

        if settings.COMPOSE_SEND_IN_BACKGROUND:
            try:
                send_message_task.delay(message.id)  # a worker picks it up
            except Exception:
                fail_message(
                    message,
                    "Could not start the background sender. Is Redis running?",
                )
        else:
            dispatch_message(message)  # send now, inside this request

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