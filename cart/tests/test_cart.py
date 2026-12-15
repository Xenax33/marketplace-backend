from decimal import Decimal

import pytest

from cart.cart import Cart
from cart.models import CartItem
from cart.tests.factories import CartItemFactory
from products.models import Product
from products.tests.factories import ProductFactory
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

UNAVAILABLE = CartItem.UnavailableReason.UNAVAILABLE
SOLD_OUT = CartItem.UnavailableReason.SOLD_OUT
NOT_ENOUGH_STOCK = CartItem.UnavailableReason.NOT_ENOUGH_STOCK


class TestCartForUser:
    def test_groups_items_by_seller_with_subtotals(self, user):
        first_seller, second_seller = UserFactory.create_batch(2)
        CartItemFactory(
            user=user,
            quantity=2,
            product=ProductFactory(
                seller=first_seller, price=Decimal('10.00'), quantity=5
            ),
        )
        CartItemFactory(
            user=user,
            product=ProductFactory(seller=first_seller, price=Decimal('5.50')),
        )
        CartItemFactory(
            user=user,
            product=ProductFactory(
                seller=second_seller, price=Decimal('100.00')
            ),
        )

        cart = Cart.for_user(user)

        assert [seller_cart.seller for seller_cart in cart.sellers] == [
            first_seller,
            second_seller,
        ]
        assert cart.sellers[0].subtotal == Decimal('25.50')
        assert cart.sellers[1].subtotal == Decimal('100.00')
        assert cart.total == Decimal('125.50')
        assert cart.item_count == 4

    def test_empty_cart(self, user):
        cart = Cart.for_user(user)

        assert cart.sellers == []
        assert cart.total == Decimal('0.00')
        assert cart.item_count == 0

    def test_excludes_other_users_items(self, user):
        CartItemFactory()

        assert Cart.for_user(user).sellers == []

    @pytest.mark.parametrize(
        ('make_unavailable', 'reason'),
        [
            (
                lambda item: setattr(item.product, 'status', 'hidden'),
                UNAVAILABLE,
            ),
            (lambda item: setattr(item.product, 'quantity', 0), SOLD_OUT),
            (lambda item: setattr(item, 'quantity', 9), NOT_ENOUGH_STOCK),
            (lambda item: item.product.seller.soft_delete(), UNAVAILABLE),
            (lambda item: item.product.category.soft_delete(), UNAVAILABLE),
            (
                lambda item: setattr(item.product.seller, 'is_active', False),
                UNAVAILABLE,
            ),
        ],
    )
    def test_unavailable_items_are_flagged_and_left_out_of_totals(
        self, user, make_unavailable, reason
    ):
        item = CartItemFactory(
            user=user,
            product=ProductFactory(price=Decimal('20.00'), quantity=1),
        )
        make_unavailable(item)
        item.product.seller.save()
        item.product.save()
        item.save()

        cart = Cart.for_user(user)

        [cart_item] = cart.sellers[0].items
        assert cart_item.unavailable_reason == reason
        assert cart_item.is_available is False
        assert cart.sellers[0].subtotal == Decimal('0.00')
        assert cart.total == Decimal('0.00')


class TestProductDeletion:
    def test_deleting_product_removes_it_from_carts(self, user):
        item = CartItemFactory(user=user)

        item.product.delete()

        assert CartItem.all_objects.get(pk=item.pk).is_deleted
        assert Cart.for_user(user).sellers == []

    def test_bulk_deleting_products_removes_them_from_carts(self, user):
        item = CartItemFactory(user=user)

        Product.objects.filter(pk=item.product_id).delete()

        assert CartItem.all_objects.get(pk=item.pk).is_deleted


class TestCartItemStr:
    def test_shows_quantity_and_product(self, user):
        item = CartItemFactory(user=user, quantity=3)

        assert str(item) == f'3 x product {item.product_id}'
