from django.db import models, transaction
from django.db.models import Count, Max, OuterRef, Q, Subquery
from django.utils import timezone

from core.managers import SoftDeleteManager, SoftDeleteQuerySet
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


class ConversationManager(
    SoftDeleteManager.from_queryset(ConversationQuerySet)
):
    def start(self, buyer, product, body):
        user_model = self.model._meta.get_field('buyer').related_model
        with transaction.atomic():
            user_model.all_objects.select_for_update().get(pk=buyer.pk)
            conversation = self.filter(
                buyer_id=buyer.pk, product_id=product.pk
            ).first()
            if conversation is None:
                conversation = self.create(buyer=buyer, product=product)
            conversation.send_message(buyer, body)
        return conversation


class MessageQuerySet(SoftDeleteQuerySet):
    def unread_for(self, user_id):
        return self.filter(read_at__isnull=True).exclude(sender_id=user_id)

    def mark_read(self):
        now = timezone.now()
        return self.update(read_at=now, updated_at=now)
