from collections import defaultdict
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.db import models, transaction

from cart.models import CartItem
from core.managers import SoftDeleteManager, SoftDeleteQuerySet
from notifications.models import Notification
from orders.exceptions import CheckoutConflictError
from payments import gateway
from products.models import Product

NOTHING_TO_CHECK_OUT_MESSAGE = 'Your cart has nothing to check out.'
NO_ADDRESS_MESSAGE = 'Add a shipping address before checking out.'
PRICES_CHANGED_MESSAGE = 'Prices changed. Please review your cart.'


class OrderQuerySet(SoftDeleteQuerySet):
    def for_list(self):
        return self.select_related('buyer', 'seller').prefetch_related('items')

    def for_detail(self):
        status_history = self.model._meta.get_field(
            'status_history'
        ).related_model
        return self.for_list().prefetch_related(
            'payments',
            'reviews',
            models.Prefetch(
                'status_history',
                queryset=status_history.objects.select_related(
                    'changed_by'
                ).order_by('created_at'),
            ),
        )


class OrderManager(SoftDeleteManager.from_queryset(OrderQuerySet)):
    def checkout(self, buyer, payment_method, expected_total, card=None):
        payment_model = self.model._meta.get_field('payments').related_model
        with transaction.atomic():
            items = [
                item
                for item in CartItem.objects.filter(
                    user_id=buyer.pk, product__deleted_at__isnull=True
                )
                .select_related('product__seller', 'product__category')
                .select_for_update(of=('self',))
                .order_by('created_at')
                if item.is_available
            ]
            if not items:
                raise ValidationError(NOTHING_TO_CHECK_OUT_MESSAGE)
            address = buyer.addresses.first()
            if address is None:
                raise ValidationError(NO_ADDRESS_MESSAGE)

            locked = Product.objects.lock_for_update(
                {item.product_id for item in items}
            )
            self._ensure_still_available(items, locked)

            total = sum((item.subtotal for item in items), Decimal('0.00'))
            if total != expected_total:
                raise CheckoutConflictError(PRICES_CHANGED_MESSAGE)

            transaction_id = ''
            if payment_method == payment_model.Method.CARD:
                try:
                    transaction_id = gateway.charge_card(card['number'])
                except gateway.CardDeclinedError as error:
                    raise ValidationError(
                        {'card': 'Your card was declined.'}
                    ) from error

            for item in items:
                item.product.remove_stock(item.quantity)
            orders = [
                self._create_for_seller(
                    buyer,
                    seller_items,
                    address,
                    payment_method,
                    transaction_id,
                    card['number'] if card else '',
                )
                for seller_items in group_by_seller(items).values()
            ]
            CartItem.objects.filter(
                pk__in=[item.pk for item in items]
            ).delete()
        return orders

    def _ensure_still_available(self, items, locked):
        requested = defaultdict(int)
        for item in items:
            product = locked.get(item.product_id)
            if product is None:
                raise CheckoutConflictError
            item.product = product
            if not item.is_available:
                raise CheckoutConflictError
            requested[product.pk] += item.quantity

        for product_id, quantity in requested.items():
            if quantity > locked[product_id].quantity:
                raise CheckoutConflictError

    def _create_for_seller(
        self,
        buyer,
        items,
        address,
        payment_method,
        transaction_id,
        card_number,
    ):
        order = self.create(
            buyer=buyer,
            seller_id=items[0].product.seller_id,
            total_amount=sum(
                (item.subtotal for item in items), Decimal('0.00')
            ),
            shipping_full_name=address.full_name,
            shipping_phone_number=address.phone_number,
            shipping_line1=address.line1,
            shipping_line2=address.line2,
            shipping_city=address.city,
            shipping_state=address.state,
            shipping_postal_code=address.postal_code,
            shipping_country=address.country,
        )
        order_item = self.model._meta.get_field('items').related_model
        order_item.objects.bulk_create(
            order_item(
                order=order,
                product=item.product,
                product_title=item.product.title,
                unit_price=item.product.price,
                quantity=item.quantity,
            )
            for item in items
        )
        payment_model = self.model._meta.get_field('payments').related_model
        payment_model.objects.record(
            order, payment_method, transaction_id, card_number
        )
        status_history = self.model._meta.get_field(
            'status_history'
        ).related_model
        status_history.objects.create(
            order=order, to_status=self.model.Status.PENDING, changed_by=buyer
        )
        Notification.objects.notify_new_order(order)
        return order


def group_by_seller(items):
    groups = defaultdict(list)
    for item in items:
        groups[item.product.seller_id].append(item)
    return groups
