from django.conf import settings
from django.db import models
from django_countries.fields import CountryField
from phonenumber_field.modelfields import PhoneNumberField

from core.models import BaseModel, SoftDeleteManager, SoftDeleteQuerySet
from listings.models import Listing


class OrderQuerySet(SoftDeleteQuerySet):
    def for_list(self):
        return self.select_related('buyer', 'seller').prefetch_related('items')

    def for_detail(self):
        return self.for_list().prefetch_related(
            'payments',
            'reviews',
            models.Prefetch(
                'status_history',
                queryset=OrderStatusHistory.objects.select_related(
                    'changed_by'
                ).order_by('created_at'),
            ),
        )


class Order(BaseModel):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        CONFIRMED = 'confirmed', 'Confirmed'
        DISPATCHED = 'dispatched', 'Dispatched'
        DELIVERED = 'delivered', 'Delivered'
        CANCELLED = 'cancelled', 'Cancelled'

    SELLER_TRANSITIONS = {
        Status.PENDING: {Status.CONFIRMED, Status.CANCELLED},
        Status.CONFIRMED: {Status.DISPATCHED, Status.CANCELLED},
        Status.DISPATCHED: {Status.DELIVERED},
    }
    BUYER_TRANSITIONS = {
        Status.PENDING: {Status.CANCELLED},
    }

    buyer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='orders',
    )
    seller = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='sales',
    )
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.PENDING
    )
    total_amount = models.DecimalField(max_digits=12, decimal_places=2)
    shipping_full_name = models.CharField(max_length=100)
    shipping_phone_number = PhoneNumberField()
    shipping_line1 = models.CharField(max_length=255)
    shipping_line2 = models.CharField(max_length=255, blank=True)
    shipping_city = models.CharField(max_length=100)
    shipping_state = models.CharField(max_length=100, blank=True)
    shipping_postal_code = models.CharField(max_length=20, blank=True)
    shipping_country = CountryField()

    objects = SoftDeleteManager.from_queryset(OrderQuerySet)()
    all_objects = models.Manager.from_queryset(OrderQuerySet)()

    def __str__(self):
        return f'Order #{self.pk}'


class OrderItem(BaseModel):
    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name='items'
    )
    listing = models.ForeignKey(
        Listing, on_delete=models.PROTECT, related_name='order_items'
    )
    listing_title = models.CharField(max_length=120)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.IntegerField()

    def __str__(self):
        return f'{self.quantity} x {self.listing_title}'

    @property
    def subtotal(self):
        return self.unit_price * self.quantity


class OrderStatusHistory(BaseModel):
    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name='status_history'
    )
    from_status = models.CharField(
        max_length=20, choices=Order.Status.choices, blank=True
    )
    to_status = models.CharField(max_length=20, choices=Order.Status.choices)
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name='order_status_changes',
    )

    class Meta:
        verbose_name_plural = 'order status history'

    def __str__(self):
        from_status = self.from_status or 'created'
        return f'Order {self.order_id}: {from_status} -> {self.to_status}'
