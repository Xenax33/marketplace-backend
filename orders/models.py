from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django_countries.fields import CountryField
from phonenumber_field.modelfields import PhoneNumberField

from core.models import BaseModel
from notifications.models import Notification
from orders.managers import OrderManager, OrderQuerySet
from products.models import Product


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

    objects = OrderManager()
    all_objects = models.Manager.from_queryset(OrderQuerySet)()

    def __str__(self):
        return f'Order #{self.pk}'

    def change_status(self, new_status, changed_by, transitions):
        with transaction.atomic():
            current_status = (
                type(self)
                .objects.select_for_update()
                .values_list('status', flat=True)
                .get(pk=self.pk)
            )
            if new_status not in transitions.get(current_status, set()):
                raise ValidationError(
                    {
                        'status': (
                            f"Can't change a {current_status} order "
                            f'to {new_status}.'
                        )
                    }
                )

            self.status = new_status
            self.save(update_fields=['status', 'updated_at'])
            if new_status == self.Status.CANCELLED:
                self.restore_stock()
                self.payments.settle_cancellation()
            elif new_status == self.Status.DELIVERED:
                self.payments.collect_cash_on_delivery()
            self.status_history.create(
                from_status=current_status,
                to_status=new_status,
                changed_by=changed_by,
            )
            Notification.objects.notify_status_changed(self, changed_by)

    def restore_stock(self):
        items = list(self.items.all())
        products = Product.all_objects.lock_for_update(
            {item.product_id for item in items}
        )
        for item in items:
            products[item.product_id].add_stock(item.quantity)


class OrderItem(BaseModel):
    order = models.ForeignKey(
        Order, on_delete=models.CASCADE, related_name='items'
    )
    product = models.ForeignKey(
        Product, on_delete=models.PROTECT, related_name='order_items'
    )
    product_title = models.CharField(max_length=120)
    unit_price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.IntegerField()

    def __str__(self):
        return f'{self.quantity} x {self.product_title}'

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
