from django.db import models

from core.models import BaseModel
from payments.managers import PaymentManager


class Payment(BaseModel):
    class Method(models.TextChoices):
        COD = 'cod', 'Cash on delivery'
        CARD = 'card', 'Card'

    class Status(models.TextChoices):
        PENDING = 'pending', 'Pending'
        PAID = 'paid', 'Paid'
        REFUNDED = 'refunded', 'Refunded'
        CANCELLED = 'cancelled', 'Cancelled'

    order = models.ForeignKey(
        'orders.Order', on_delete=models.PROTECT, related_name='payments'
    )
    method = models.CharField(max_length=10, choices=Method.choices)
    status = models.CharField(max_length=10, choices=Status.choices)
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    card_last4 = models.CharField(max_length=4, blank=True)
    transaction_id = models.CharField(max_length=64, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    objects = PaymentManager()

    def __str__(self):
        return f'{self.get_method_display()} payment for order {self.order_id}'
