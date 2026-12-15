from django.conf import settings
from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from .gateway import (
    FAILURE_MESSAGES,
    INSUFFICIENT_BALANCE,
    SUCCESS_CODES,
    GatewayError,
    send_sms,
)
from .models import Message, MessageRecipient

BATCH_SIZE = 100  # numbers per request to the provider
RecipientStatus = MessageRecipient.Status


def create_message(user, body, validation):
    """Save the message and one 'queued' row per recipient, all or nothing."""
    summary = validation["summary"]
    with transaction.atomic():
        message = Message.objects.create(
            body=body,
            encoding=summary["encoding"],
            segments=summary["segments"],
            sender_id=settings.AFRICASTALKING_SENDER_ID,
            recipient_count=summary["recipient_count"],
            created_by=user,
        )
        MessageRecipient.objects.bulk_create(
            [
                MessageRecipient(message=message, contact_id=r["id"], name=r["name"], phone=r["phone"])
                for r in validation["recipients"]
            ]
        )
    return message


def _mark_failed(recipients, reason, retryable=False):
    now = timezone.now()
    for r in recipients:
        r.status = RecipientStatus.FAILED
        r.failure_reason = reason[:255]
        r.retryable = retryable
        r.updated_at = now
    MessageRecipient.objects.bulk_update(
        recipients, ["status", "failure_reason", "retryable", "updated_at"]
    )


def fail_message(message, reason, retryable=False):
    """Mark a message and all its still-queued recipients as failed."""
    _mark_failed(list(message.recipients.filter(status=RecipientStatus.QUEUED)), reason, retryable)
    message.status = Message.Status.FAILED
    message.error = reason
    message.completed_at = timezone.now()
    message.save(update_fields=["status", "error", "completed_at"])


def dispatch_message(message):
    """Send every queued recipient through the SMS provider, in batches."""
    message.status = Message.Status.SENDING
    message.save(update_fields=["status"])

    pending = list(message.recipients.filter(status=RecipientStatus.QUEUED))
    stop_reason = ""

    for start in range(0, len(pending), BATCH_SIZE):
        batch = pending[start:start + BATCH_SIZE]

        # After "insufficient balance", don't keep trying the remaining batches.
        # These were never sent, so they can safely be retried later.
        if stop_reason:
            _mark_failed(batch, stop_reason, retryable=True)
            continue

        by_phone = {r.phone: r for r in batch}
        try:
            results, provider_summary = send_sms(list(by_phone), message.body)
        except GatewayError as exc:
            # We can't be sure the provider didn't accept the batch, so not retryable
            _mark_failed(batch, str(exc))
            continue

        now = timezone.now()
        for item in results:
            r = by_phone.get(item.get("number"))
            if r is None:
                continue
            code = item.get("statusCode")
            message_id = item.get("messageId")
            r.provider_status_code = code
            r.provider_status = item.get("status", "")
            r.provider_message_id = message_id if message_id not in (None, "", "None") else None
            r.cost = item.get("cost", "")
            r.updated_at = now
            if code in SUCCESS_CODES:
                r.status = RecipientStatus.SUBMITTED
                r.submitted_at = now
            else:
                r.status = RecipientStatus.FAILED
                r.failure_reason = FAILURE_MESSAGES.get(code, r.provider_status or f"Provider code {code}")
                r.retryable = code == INSUFFICIENT_BALANCE
                if code == INSUFFICIENT_BALANCE:
                    stop_reason = FAILURE_MESSAGES[INSUFFICIENT_BALANCE]

        # Numbers the provider didn't mention at all were not accepted
        for r in batch:
            if r.status == RecipientStatus.QUEUED:
                r.status = RecipientStatus.FAILED
                r.failure_reason = (provider_summary or "Not accepted by the provider")[:255]
                r.updated_at = now

        MessageRecipient.objects.bulk_update(
            batch,
            [
                "status", "provider_status_code", "provider_status", "provider_message_id",
                "cost", "failure_reason", "retryable", "submitted_at", "updated_at",
            ],
        )

    # ---------- Final status of the whole message ----------
    accepted = message.recipients.filter(
        status__in=[RecipientStatus.SUBMITTED, RecipientStatus.DELIVERED]
    ).count()
    message.status = Message.Status.COMPLETED if accepted else Message.Status.FAILED
    if stop_reason:
        message.error = stop_reason
    elif not accepted:
        first = message.recipients.filter(status=RecipientStatus.FAILED).first()
        message.error = first.failure_reason if first else "No recipients were accepted."
    message.completed_at = timezone.now()
    message.save(update_fields=["status", "error", "completed_at"])


def message_report(message):
    """Where every recipient of a message stands right now."""
    rows = message.recipients.values("status").annotate(n=Count("id"))
    counts = {status: 0 for status in RecipientStatus.values}
    for row in rows:
        counts[row["status"]] = row["n"]

    failure_groups = (
        message.recipients.filter(status=RecipientStatus.FAILED)
        .values("failure_reason")
        .annotate(n=Count("id"))
        .order_by("-n")[:10]
    )
    failures = list(
        message.recipients.filter(status=RecipientStatus.FAILED)
        .values("name", "phone", "failure_reason")[:20]
    )

    return {
        "id": message.id,
        "status": message.status,
        "error": message.error,
        "recipient_count": message.recipient_count,
        "encoding": message.encoding,
        "segments": message.segments,
        "counts": counts,
        "processed": counts["submitted"] + counts["delivered"] + counts["failed"],
        "failure_summary": [
            {"reason": g["failure_reason"] or "Unknown reason", "count": g["n"]}
            for g in failure_groups
        ],
        "failures": failures,
    }