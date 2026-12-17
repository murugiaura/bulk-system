from django.conf import settings
from django.db import models

from contacts.models import Contact


class Message(models.Model):
    """One SMS sent to one or more recipients."""

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        SENDING = "sending", "Sending"
        COMPLETED = "completed", "Completed"  # finished; at least one number accepted
        FAILED = "failed", "Failed"           # finished; no number accepted

    body = models.TextField()
    encoding = models.CharField(max_length=10)
    segments = models.PositiveSmallIntegerField()
    sender_id = models.CharField(max_length=20, blank=True)
    recipient_count = models.PositiveIntegerField(default=0)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)
    error = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="messages_sent",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["status"]),
            models.Index(fields=["-created_at"]),
        ]

    def __str__(self):
        return f"Message {self.id} ({self.status})"


class MessageRecipient(models.Model):
    """One phone number's copy of a message, with its own status."""

    class Status(models.TextChoices):
        QUEUED = "queued", "Queued"
        SUBMITTED = "submitted", "Submitted"
        DELIVERED = "delivered", "Delivered"
        FAILED = "failed", "Failed"

    message = models.ForeignKey(Message, on_delete=models.CASCADE, related_name="recipients")
    contact = models.ForeignKey(
        Contact,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="message_deliveries",
    )
    # A copy of the name and phone at sending time, kept even if the contact changes later
    name = models.CharField(max_length=150)
    phone = models.CharField(max_length=15)

    status = models.CharField(max_length=10, choices=Status.choices, default=Status.QUEUED)
    provider_message_id = models.CharField(max_length=100, null=True, blank=True, db_index=True)
    provider_status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    provider_status = models.CharField(max_length=50, blank=True)
    cost = models.CharField(max_length=30, blank=True)
    failure_reason = models.CharField(max_length=255, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    delivered_at = models.DateTimeField(null=True, blank=True)
    retryable = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["message", "phone"], name="unique_phone_per_message")
        ]
        indexes = [models.Index(fields=["message", "status"])]

    def __str__(self):
        return f"{self.phone} ({self.status})"
    
    
class DeliveryReportLog(models.Model):
    """Every delivery report received from a provider, exactly as it arrived."""

    provider = models.CharField(max_length=20)
    method = models.CharField(max_length=6)
    payload = models.TextField()  # the raw fields, as JSON text
    outcome = models.CharField(max_length=40)  # delivered, failed, in_progress, unknown_message...
    recipient = models.ForeignKey(
        MessageRecipient, null=True, blank=True, on_delete=models.SET_NULL, related_name="report_logs"
    )
    received_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-received_at"]

    def __str__(self):
        return f"{self.provider} report ({self.outcome})"   