from celery import shared_task

from .models import Message
from .services import dispatch_message


@shared_task
def send_message_task(message_id):
    # "Claim" the message: only one worker can change it from queued to sending
    claimed = Message.objects.filter(id=message_id, status=Message.Status.QUEUED).update(
        status=Message.Status.SENDING
    )
    if not claimed:
        return  # already picked up elsewhere; never send twice

    dispatch_message(Message.objects.get(id=message_id))