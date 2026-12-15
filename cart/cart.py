from dataclasses import dataclass, field
from decimal import Decimal

from cart.models import CartItem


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

    @classmethod
    def for_user(cls, user):
        items = (
            CartItem.objects.filter(user_id=user.pk)
            .with_product_details()
            .order_by('created_at')
        )
        sellers = {}
        for item in items:
            seller = item.product.seller
            seller_cart = sellers.setdefault(
                seller.pk, SellerCart(seller=seller)
            )
            seller_cart.items.append(item)
            if item.is_available:
                seller_cart.subtotal += item.subtotal

        seller_carts = list(sellers.values())
        return cls(
            sellers=seller_carts,
            total=sum(
                (seller_cart.subtotal for seller_cart in seller_carts),
                Decimal('0.00'),
            ),
            item_count=sum(item.quantity for item in items),
        )
