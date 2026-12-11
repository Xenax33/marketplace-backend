from collections import defaultdict
from decimal import Decimal

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from cart.models import CartItem
from listings.models import Listing
from notifications.services import notify_new_order, notify_status_changed
from orders.exceptions import CheckoutConflictError
from orders.models import Order, OrderItem, OrderStatusHistory
from payments import gateway
from payments.models import Payment

PRICES_CHANGED_MESSAGE = 'Prices changed. Please review your cart.'


def lock_listings(listing_ids):
    listings = (
        Listing.objects.select_related('seller', 'category')
        .select_for_update(of=('self',))
        .filter(pk__in=listing_ids)
        .order_by('pk')
    )
    return {listing.pk: listing for listing in listings}


def checkout(buyer, address, payment_method, expected_total, card=None):
    with transaction.atomic():
        items = list(
            CartItem.objects.filter(
                user_id=buyer.pk, listing__deleted_at__isnull=True
            )
            .select_related('listing__seller', 'listing__category')
            .select_for_update(of=('self',))
            .order_by('created_at')
        )
        items = [item for item in items if item.is_available]
        if not items:
            raise ValidationError(
                {'non_field_errors': ['Your cart has nothing to check out.']}
            )

        locked = lock_listings({item.listing_id for item in items})
        ensure_still_available(items, locked)

        total = sum((item.subtotal for item in items), Decimal('0.00'))
        if total != expected_total:
            raise CheckoutConflictError(PRICES_CHANGED_MESSAGE)

        transaction_id = ''
        if payment_method == Payment.Method.CARD:
            try:
                transaction_id = gateway.charge_card(card['number'])
            except gateway.CardDeclinedError as error:
                raise ValidationError(
                    {'card': ['Your card was declined.']}
                ) from error

        reduce_stock(items)
        orders = [
            create_order(
                buyer,
                seller_items,
                address,
                payment_method,
                transaction_id,
                card,
            )
            for seller_items in group_by_seller(items).values()
        ]
        CartItem.objects.filter(pk__in=[item.pk for item in items]).delete()
    return orders


def ensure_still_available(items, locked):
    requested = defaultdict(int)
    for item in items:
        listing = locked.get(item.listing_id)
        if listing is None:
            raise CheckoutConflictError
        item.listing = listing
        if not item.is_available:
            raise CheckoutConflictError
        requested[listing.pk] += item.quantity

    for listing_id, quantity in requested.items():
        if quantity > locked[listing_id].quantity:
            raise CheckoutConflictError


def reduce_stock(items):
    for item in items:
        listing = item.listing
        listing.quantity -= item.quantity
        listing.save(update_fields=['quantity', 'updated_at'])


def group_by_seller(items):
    groups = defaultdict(list)
    for item in items:
        groups[item.listing.seller_id].append(item)
    return groups


def create_order(buyer, items, address, payment_method, transaction_id, card):
    total = sum((item.subtotal for item in items), Decimal('0.00'))
    order = Order.objects.create(
        buyer=buyer,
        seller_id=items[0].listing.seller_id,
        total_amount=total,
        shipping_full_name=address.full_name,
        shipping_phone_number=address.phone_number,
        shipping_line1=address.line1,
        shipping_line2=address.line2,
        shipping_city=address.city,
        shipping_state=address.state,
        shipping_postal_code=address.postal_code,
        shipping_country=address.country,
    )
    OrderItem.objects.bulk_create(
        OrderItem(
            order=order,
            listing=item.listing,
            listing_title=item.listing.title,
            unit_price=item.listing.price,
            quantity=item.quantity,
        )
        for item in items
    )
    is_card = payment_method == Payment.Method.CARD
    Payment.objects.create(
        order=order,
        method=payment_method,
        status=Payment.Status.PAID if is_card else Payment.Status.PENDING,
        amount=total,
        card_last4=card['number'][-4:] if is_card else '',
        transaction_id=transaction_id,
        paid_at=timezone.now() if is_card else None,
    )
    OrderStatusHistory.objects.create(
        order=order, to_status=Order.Status.PENDING, changed_by=buyer
    )
    notify_new_order(order, buyer)
    return order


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
        notify_status_changed(order, changed_by)
    return Order.objects.for_detail().get(pk=order.pk)


def restore_stock(order):
    items = list(order.items.all())
    listings = {
        listing.pk: listing
        for listing in Listing.all_objects.select_for_update()
        .filter(pk__in={item.listing_id for item in items})
        .order_by('pk')
    }
    for item in items:
        listing = listings[item.listing_id]
        listing.quantity += item.quantity
        listing.save(update_fields=['quantity', 'updated_at'])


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
