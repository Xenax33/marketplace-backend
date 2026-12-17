from django.conf import settings
from django.db import models
from django.utils import timezone

from core.models import BaseModel
from notifications.managers import NotificationManager


class Notification(BaseModel):
    class Type(models.TextChoices):
        NEW_ORDER = 'new_order', 'New order'
        ORDER_STATUS_CHANGED = 'order_status_changed', 'Order status changed'
        ORDER_CANCELLED_BY_BUYER = (
            'order_cancelled_by_buyer',
            'Order cancelled by buyer',
        )
        NEW_MESSAGE = 'new_message', 'New message'
        NEW_REVIEW = 'new_review', 'New review'
        WISHLIST_BACK_IN_STOCK = (
            'wishlist_back_in_stock',
            'Wishlist item back in stock',
        )
        WISHLIST_PRICE_DROP = 'wishlist_price_drop', 'Wishlist price drop'

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='notifications',
    )
    notification_type = models.CharField(max_length=30, choices=Type.choices)
    message = models.TextField()
    order = models.ForeignKey(
        'orders.Order',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications',
    )
    conversation = models.ForeignKey(
        'chat.Conversation',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications',
    )
    product = models.ForeignKey(
        'products.Product',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='notifications',
    )
    read_at = models.DateTimeField(null=True, blank=True)

    objects = NotificationManager()

    def __str__(self):
        return (
            f'{self.get_notification_type_display()} for {self.recipient_id}'
        )

    @property
    def is_read(self):
        return self.read_at is not None

    def set_read(self, is_read):
        self.read_at = (self.read_at or timezone.now()) if is_read else None
        self.save(update_fields=['read_at', 'updated_at'])
