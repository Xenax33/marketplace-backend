from django.db import models
from django.db.models import Count, Max, OuterRef, Q, Subquery

from core.managers import SoftDeleteQuerySet
from products.models import ProductImage


class ConversationQuerySet(SoftDeleteQuerySet):
    def for_participant(self, user_id):
        return self.filter(Q(buyer_id=user_id) | Q(product__seller_id=user_id))

    def with_inbox_details(self, user_id):
        message = self.model._meta.get_field('messages').related_model
        latest_message = message.objects.filter(
            conversation_id=OuterRef('pk')
        ).order_by('-created_at', '-pk')
        unread_for_user = Q(
            messages__read_at__isnull=True,
            messages__deleted_at__isnull=True,
        ) & ~Q(messages__sender_id=user_id)
        return (
            self.select_related('buyer', 'product__seller')
            .prefetch_related(
                models.Prefetch(
                    'product__images',
                    queryset=ProductImage.objects.order_by('position'),
                    to_attr='ordered_images',
                )
            )
            .annotate(
                last_message_at=Max('messages__created_at'),
                last_message_body=Subquery(latest_message.values('body')[:1]),
                last_message_sender_id=Subquery(
                    latest_message.values('sender_id')[:1]
                ),
                unread_count=Count('messages', filter=unread_for_user),
            )
        )
