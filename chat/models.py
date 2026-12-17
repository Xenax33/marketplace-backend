from django.conf import settings
from django.db import models, transaction

from chat.managers import (
    ConversationManager,
    ConversationQuerySet,
    MessageQuerySet,
)
from core.managers import SoftDeleteManager
from core.models import BaseModel
from notifications.models import Notification
from products.models import Product


class Conversation(BaseModel):
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name='conversations'
    )
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='conversations',
    )

    objects = ConversationManager()
    all_objects = models.Manager.from_queryset(ConversationQuerySet)()

    def __str__(self):
        return f'Conversation {self.pk} about product {self.product_id}'

    def other_participant_id(self, user_id):
        if user_id == self.buyer_id:
            return self.product.seller_id
        return self.buyer_id

    def send_message(self, sender, body):
        recipient_id = self.other_participant_id(sender.pk)
        with transaction.atomic():
            type(self).all_objects.select_for_update().get(pk=self.pk)
            recipient_had_unread = self.messages.unread_for(
                recipient_id
            ).exists()
            message = self.messages.create(sender=sender, body=body)
            if not recipient_had_unread:
                Notification.objects.notify_new_message(
                    self, sender, recipient_id
                )
        return message

    def mark_read_for(self, user):
        return self.messages.unread_for(user.pk).mark_read()


class Message(BaseModel):
    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name='messages'
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='sent_messages',
    )
    body = models.TextField()
    read_at = models.DateTimeField(null=True, blank=True)

    objects = SoftDeleteManager.from_queryset(MessageQuerySet)()

    def __str__(self):
        return f'Message {self.pk} in conversation {self.conversation_id}'

    @property
    def is_read(self):
        return self.read_at is not None
