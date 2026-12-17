from datetime import datetime, time, timedelta

from django.conf import settings
from django.db.models import Count, Q
from django.utils import timezone

from compose.history_views import annotated_messages
from compose.models import Message, MessageRecipient
from compose.serializers import MessageHistorySerializer
from contacts.models import Contact
from contacts.serializers import ContactSerializer

ALLOWED_RANGES = (7, 30, 90)
DEFAULT_RANGE = 30
Status = MessageRecipient.Status


def _range_start(days):
    """Midnight (Kenyan time) at the start of the first day in the range.
    A range of 7 days means today and the 6 days before it."""
    first_day = timezone.localdate() - timedelta(days=days - 1)
    return timezone.make_aware(datetime.combine(first_day, time.min))


def _contacts():
    week_ago = timezone.now() - timedelta(days=7)
    return Contact.objects.aggregate(
        total=Count("id"),
        manual=Count("id", filter=Q(source=Contact.Source.MANUAL)),
        imported=Count("id", filter=Q(source=Contact.Source.IMPORTED)),
        new_last_7_days=Count("id", filter=Q(date_added__gte=week_ago)),
    )


def _messages_and_activity(days):
    start = _range_start(days)

    # Recipient totals for messages sent in the range, in one query
    totals = MessageRecipient.objects.filter(message__created_at__gte=start).aggregate(
        recipients=Count("id"),
        delivered=Count("id", filter=Q(status=Status.DELIVERED)),
        submitted=Count("id", filter=Q(status=Status.SUBMITTED)),
        failed=Count("id", filter=Q(status=Status.FAILED)),
        queued=Count("id", filter=Q(status=Status.QUEUED)),
    )
    totals["delivery_rate"] = (
        round(totals["delivered"] / totals["recipients"], 4) if totals["recipients"] else None
    )

    # Group messages by day in Python, so it works the same on any database
    per_day = {}
    rows = Message.objects.filter(created_at__gte=start).values_list("created_at", "recipient_count")
    for created_at, recipient_count in rows:
        day = timezone.localtime(created_at).date()
        entry = per_day.setdefault(day, {"messages": 0, "recipients": 0})
        entry["messages"] += 1
        entry["recipients"] += recipient_count
    totals["count"] = sum(entry["messages"] for entry in per_day.values())

    # One entry for every day in the range, including days with no messages
    today = timezone.localdate()
    activity = []
    for offset in range(days - 1, -1, -1):
        day = today - timedelta(days=offset)
        entry = per_day.get(day, {"messages": 0, "recipients": 0})
        activity.append({"date": day.isoformat(), **entry})

    return totals, activity


def _system_status():
    """Plain facts about the configuration. Never includes any keys or secrets."""
    provider = getattr(settings, "SMS_PROVIDER", "africastalking")
    is_africastalking = provider == "africastalking"
    names = {"africastalking": "Africa's Talking", "onfon": "Onfon Media"}

    if is_africastalking:
        has_sender_id = bool(settings.AFRICASTALKING_SENDER_ID)
    else:
        has_sender_id = bool(getattr(settings, "ONFON_SENDER_ID", ""))
    
    return {
        "provider": provider,
        "provider_name": names.get(provider, provider),
        "sandbox": is_africastalking and settings.AFRICASTALKING_SANDBOX,
        "background_sending": settings.COMPOSE_SEND_IN_BACKGROUND,
        # Delivery reports are only built for Africa's Talking so far
        "delivery_reports": is_africastalking and bool(settings.AFRICASTALKING_CALLBACK_TOKEN),
        "sender_id": has_sender_id,
    }


def build_dashboard(days):
    messages, activity = _messages_and_activity(days)

    recent_messages = annotated_messages(Message.objects.all()).order_by("-created_at")[:5]
    recent_contacts = Contact.objects.order_by("-date_added")[:5]

    return {
        "range_days": days,
        "contacts": _contacts(),
        "messages": messages,
        "activity": activity,
        "recent_messages": MessageHistorySerializer(recent_messages, many=True).data,
        "recent_contacts": ContactSerializer(recent_contacts, many=True).data,
        "system": _system_status(),
    }