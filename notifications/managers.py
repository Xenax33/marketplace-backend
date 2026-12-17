from django.utils import timezone

from core.managers import SoftDeleteManager, SoftDeleteQuerySet


class NotificationQuerySet(SoftDeleteQuerySet):
    def unread(self):
        return self.filter(read_at__isnull=True)

    def mark_read(self):
        now = timezone.now()
        return self.unread().update(read_at=now, updated_at=now)


class NotificationManager(
    SoftDeleteManager.from_queryset(NotificationQuerySet)
):
    def notify_new_order(self, order):
        return self.create(
            recipient_id=order.seller_id,
            notification_type=self.model.Type.NEW_ORDER,
            message=(
                f'New order #{order.pk} from {order.buyer.username}: '
                f'${order.total_amount}.'
            ),
            order=order,
        )

    def notify_status_changed(self, order, changed_by):
        if changed_by.pk == order.buyer_id:
            return self.create(
                recipient_id=order.seller_id,
                notification_type=self.model.Type.ORDER_CANCELLED_BY_BUYER,
                message=f'{changed_by.username} cancelled order #{order.pk}.',
                order=order,
            )
        return self.create(
            recipient_id=order.buyer_id,
            notification_type=self.model.Type.ORDER_STATUS_CHANGED,
            message=f'Your order #{order.pk} was {order.status}.',
            order=order,
        )

    def notify_new_message(self, conversation, sender, recipient_id):
        return self.create(
            recipient_id=recipient_id,
            notification_type=self.model.Type.NEW_MESSAGE,
            message=(
                f'{sender.username} sent you a message about '
                f'"{conversation.product.title}".'
            ),
            conversation=conversation,
        )

    def notify_new_review(self, order, review):
        return self.create(
            recipient_id=order.seller_id,
            notification_type=self.model.Type.NEW_REVIEW,
            message=(
                f'{order.buyer.username} left you a {review.rating}-star '
                f'review for order #{order.pk}.'
            ),
            order=order,
        )

    def notify_wishlist_back_in_stock(self, product):
        return self._notify_wishlisters(
            product,
            self.model.Type.WISHLIST_BACK_IN_STOCK,
            f'"{product.title}" is back in stock.',
        )

    def notify_wishlist_price_drop(self, product, old_price):
        return self._notify_wishlisters(
            product,
            self.model.Type.WISHLIST_PRICE_DROP,
            f'"{product.title}" dropped from ${old_price:.2f} '
            f'to ${product.price:.2f}.',
        )

    def _notify_wishlisters(self, product, notification_type, message):
        recipient_ids = product.wishlist_items.filter(
            user__is_active=True, user__deleted_at__isnull=True
        ).values_list('user_id', flat=True)
        return self.bulk_create(
            self.model(
                recipient_id=recipient_id,
                notification_type=notification_type,
                message=message,
                product=product,
            )
            for recipient_id in recipient_ids
        )
