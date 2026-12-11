from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from orders.models import Order, OrderStatusHistory
from payments.models import Payment
from products.models import Product


def change_status(order_id, new_status, changed_by, transitions):
    with transaction.atomic():
        order = Order.objects.select_for_update().get(pk=order_id)
        if new_status not in transitions.get(order.status, set()):
            raise ValidationError(
                {
                    'status': [
                        f"Can't change a {order.status} order to {new_status}."
                    ]
                }
            )

        previous_status = order.status
        order.status = new_status
        order.save(update_fields=['status', 'updated_at'])
        if new_status == Order.Status.CANCELLED:
            restore_stock(order)
            settle_cancelled_payments(order)
        elif new_status == Order.Status.DELIVERED:
            collect_cash_on_delivery(order)
        OrderStatusHistory.objects.create(
            order=order,
            from_status=previous_status,
            to_status=new_status,
            changed_by=changed_by,
        )
    return Order.objects.for_detail().get(pk=order.pk)


def restore_stock(order):
    items = list(order.items.all())
    products = {
        product.pk: product
        for product in Product.all_objects.select_for_update()
        .filter(pk__in={item.product_id for item in items})
        .order_by('pk')
    }
    for item in items:
        product = products[item.product_id]
        product.quantity += item.quantity
        product.save(update_fields=['quantity', 'updated_at'])


def settle_cancelled_payments(order):
    now = timezone.now()
    order.payments.filter(status=Payment.Status.PAID).update(
        status=Payment.Status.REFUNDED, updated_at=now
    )
    order.payments.filter(status=Payment.Status.PENDING).update(
        status=Payment.Status.CANCELLED, updated_at=now
    )


def collect_cash_on_delivery(order):
    now = timezone.now()
    order.payments.filter(
        method=Payment.Method.COD, status=Payment.Status.PENDING
    ).update(status=Payment.Status.PAID, paid_at=now, updated_at=now)
