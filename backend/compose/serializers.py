from django.db.models import Count
from rest_framework import serializers

from .models import Message, MessageRecipient


class MessageHistorySerializer(serializers.ModelSerializer):
    counts = serializers.SerializerMethodField()
    sent_by = serializers.SerializerMethodField()

    class Meta:
        model = Message
        fields = [
            "id", "body", "encoding", "segments", "recipient_count",
            "status", "error", "created_at", "completed_at", "counts", "sent_by",
        ]

    def get_counts(self, obj):
        # These numbers are calculated by the database query in the view
        return {
            "delivered": obj.delivered_count,
            "submitted": obj.submitted_count,
            "failed": obj.failed_count,
            "queued": obj.queued_count,
        }

    def get_sent_by(self, obj):
        user = obj.created_by
        return str(getattr(user, user.USERNAME_FIELD)) if user else None


class MessageDetailSerializer(MessageHistorySerializer):
    """The list fields, plus why recipients failed and how many can be retried."""

    failure_summary = serializers.SerializerMethodField()
    retryable_count = serializers.SerializerMethodField()

    class Meta(MessageHistorySerializer.Meta):
        fields = MessageHistorySerializer.Meta.fields + ["failure_summary", "retryable_count"]

    def get_failure_summary(self, obj):
        rows = (
            obj.recipients.filter(status=MessageRecipient.Status.FAILED)
            .values("failure_reason")
            .annotate(n=Count("id"))
            .order_by("-n")[:10]
        )
        return [{"reason": r["failure_reason"] or "Unknown reason", "count": r["n"]} for r in rows]

    def get_retryable_count(self, obj):
        return obj.recipients.filter(
            status=MessageRecipient.Status.FAILED, retryable=True
        ).count()


class MessageRecipientSerializer(serializers.ModelSerializer):
    class Meta:
        model = MessageRecipient
        fields = [
            "id", "name", "phone", "status", "provider_status",
            "failure_reason", "cost", "submitted_at", "delivered_at",
        ]