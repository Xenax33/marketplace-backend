from django.db import transaction
from django.utils import timezone

from chat.models import Conversation, Message
from notifications.models import Notification
from users.models import User


def start_conversation(buyer, product, body):
    with transaction.atomic():
        User.all_objects.select_for_update().get(pk=buyer.pk)
        conversation = Conversation.objects.filter(
            buyer_id=buyer.pk, product_id=product.pk
        ).first()
        if conversation is None:
            conversation = Conversation.objects.create(
                buyer=buyer, product=product
            )
        send_message(conversation, buyer, body)
    return conversation


def send_message(conversation, sender, body):
    recipient_id = conversation.other_participant_id(sender.pk)
    with transaction.atomic():
        Conversation.all_objects.select_for_update().get(pk=conversation.pk)
        recipient_had_unread = (
            conversation.messages.filter(read_at__isnull=True)
            .exclude(sender_id=recipient_id)
            .exists()
        )
        message = Message.objects.create(
            conversation=conversation, sender=sender, body=body
        )
        if not recipient_had_unread:
            Notification.objects.notify_new_message(
                conversation, sender, recipient_id
            )
    return message


def mark_conversation_read(conversation, user):
    now = timezone.now()
    return (
        conversation.messages.filter(read_at__isnull=True)
        .exclude(sender_id=user.pk)
        .update(read_at=now, updated_at=now)
    )
