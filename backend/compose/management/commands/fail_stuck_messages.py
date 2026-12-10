from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from compose.models import Message, MessageRecipient
from compose.services import fail_message

REASON = (
    "Sending was interrupted. Check the provider's dashboard before sending again, "
    "to avoid sending duplicates."
)


class Command(BaseCommand):
    help = "Marks messages stuck in 'queued' or 'sending' as finished, so they can be reviewed."

    def add_arguments(self, parser):
        parser.add_argument("--minutes", type=int, default=30, help="How old a stuck message must be")

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(minutes=options["minutes"])
        stuck = Message.objects.filter(
            status__in=[Message.Status.QUEUED, Message.Status.SENDING],
            created_at__lt=cutoff,
        )

        for message in stuck:
            fail_message(message, REASON)  # marks the unsent recipients as failed

            # If some recipients were accepted before the interruption, it's not a total failure
            accepted = message.recipients.filter(
                status__in=[MessageRecipient.Status.SUBMITTED, MessageRecipient.Status.DELIVERED]
            ).exists()
            if accepted:
                message.status = Message.Status.COMPLETED
                message.save(update_fields=["status"])

            self.stdout.write(f"Message {message.id}: marked as interrupted.")

        self.stdout.write(self.style.SUCCESS(f"Done. {stuck.count()} message(s) checked."))