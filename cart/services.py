from dataclasses import dataclass, field
from decimal import Decimal

from django.db import transaction
from rest_framework.exceptions import ValidationError

from cart.models import CartItem
from users.models import User


@dataclass
class SellerCart:
    seller: object
    items: list = field(default_factory=list)
    subtotal: Decimal = Decimal('0.00')


@dataclass
class Cart:
    sellers: list
    total: Decimal
    item_count: int


def get_cart(user):
    items = (
        CartItem.objects.filter(user_id=user.pk)
        .with_product_details()
        .order_by('created_at')
    )
    sellers = {}
    for item in items:
        seller = item.product.seller
        seller_cart = sellers.setdefault(seller.pk, SellerCart(seller=seller))
        seller_cart.items.append(item)
        if item.is_available:
            seller_cart.subtotal += item.subtotal

    seller_carts = list(sellers.values())
    return Cart(
        sellers=seller_carts,
        total=sum(
            (seller_cart.subtotal for seller_cart in seller_carts),
            Decimal('0.00'),
        ),
        item_count=sum(item.quantity for item in items),
    )


def add_to_cart(user, product, quantity):
    with transaction.atomic():
        User.all_objects.select_for_update().get(pk=user.pk)
        existing = CartItem.objects.filter(
            user_id=user.pk, product_id=product.pk
        ).first()
        in_cart = existing.quantity if existing else 0
        if in_cart + quantity > product.quantity:
            raise ValidationError(
                {
                    'quantity': [
                        f'Only {product.quantity} available '
                        f'({in_cart} already in your cart).'
                    ]
                }
            )
        if existing is None:
            return CartItem.objects.create(
                user=user, product=product, quantity=quantity
            )
        existing.quantity += quantity
        existing.save(update_fields=['quantity', 'updated_at'])
        return existing
