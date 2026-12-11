from django.conf import settings
from django.db import models
from django.db.models import Count, Max, OuterRef, Q, Subquery

from core.models import BaseModel, SoftDeleteManager, SoftDeleteQuerySet
from listings.models import Listing, ListingImage


class ConversationQuerySet(SoftDeleteQuerySet):
    def for_participant(self, user_id):
        return self.filter(Q(buyer_id=user_id) | Q(listing__seller_id=user_id))

    def with_inbox_details(self, user_id):
        latest_message = Message.objects.filter(
            conversation_id=OuterRef('pk')
        ).order_by('-created_at', '-pk')
        unread_for_user = Q(
            messages__read_at__isnull=True,
            messages__deleted_at__isnull=True,
        ) & ~Q(messages__sender_id=user_id)
        return (
            self.select_related('buyer', 'listing__seller')
            .prefetch_related(
                models.Prefetch(
                    'listing__images',
                    queryset=ListingImage.objects.order_by('position'),
                    to_attr='ordered_images',
                )
            )
            .annotate(
                last_message_at=Max(
                    'messages__created_at',
                    filter=Q(messages__deleted_at__isnull=True),
                ),
                last_message_body=Subquery(latest_message.values('body')[:1]),
                last_message_sender_id=Subquery(
                    latest_message.values('sender_id')[:1]
                ),
                unread_count=Count('messages', filter=unread_for_user),
            )
        )


class Conversation(BaseModel):
    listing = models.ForeignKey(
        Listing, on_delete=models.PROTECT, related_name='conversations'
    )
    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='conversations',
    )

    objects = SoftDeleteManager.from_queryset(ConversationQuerySet)()
    all_objects = models.Manager.from_queryset(ConversationQuerySet)()

    def __str__(self):
        return f'Conversation {self.pk} about listing {self.listing_id}'

    def other_participant_id(self, user_id):
        if user_id == self.buyer_id:
            return self.listing.seller_id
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
