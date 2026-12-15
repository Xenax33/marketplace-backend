from django.conf import settings
from django.db import models

from chat.managers import ConversationQuerySet
from core.managers import SoftDeleteManager
from core.models import BaseModel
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

    objects = SoftDeleteManager.from_queryset(ConversationQuerySet)()
    all_objects = models.Manager.from_queryset(ConversationQuerySet)()

    def __str__(self):
        return f'Conversation {self.pk} about product {self.product_id}'

    def other_participant_id(self, user_id):
        if user_id == self.buyer_id:
            return self.product.seller_id
        return self.buyer_id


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

    def __str__(self):
        return f'Message {self.pk} in conversation {self.conversation_id}'

    @property
    def is_read(self):
        return self.read_at is not None
