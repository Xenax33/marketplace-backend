from decimal import Decimal

import pytest

from cart.tests.factories import CartItemFactory
from core.tests.helpers import run_in_parallel
from orders import services
from orders.models import Order
from orders.tests.factories import (
    OrderFactory,
    OrderItemFactory,
    PaymentFactory,
)
from products.models import Product
from products.tests.factories import ProductFactory
from users.tests.factories import AddressFactory, UserFactory

pytestmark = pytest.mark.django_db(transaction=True)

TEST_CARD = {'number': '4242424242424242'}


class TestCheckoutConcurrency:
    def test_two_buyers_cannot_both_buy_the_last_unit(self):
        product = ProductFactory(quantity=1, price=Decimal('50.00'))
        jobs = []
        for buyer in UserFactory.create_batch(2):
            CartItemFactory(user=buyer, product=product)
            AddressFactory(user=buyer)
            jobs.append(
                lambda buyer=buyer: Order.objects.checkout(
                    buyer, 'card', Decimal('50.00'), TEST_CARD
                )
            )

        outcomes = run_in_parallel(*jobs)

        assert outcomes.count('ok') == 1
        assert Order.objects.count() == 1
        product.refresh_from_db()
        assert (product.quantity, product.status) == (
            0,
            Product.Status.SOLD_OUT,
        )

    def test_double_submitted_checkout_creates_one_order(self):
        product = ProductFactory(quantity=10, price=Decimal('20.00'))
        buyer = UserFactory()
        CartItemFactory(user=buyer, product=product, quantity=2)
        AddressFactory(user=buyer)

        def place_order():
            Order.objects.checkout(buyer, 'card', Decimal('40.00'), TEST_CARD)

        outcomes = run_in_parallel(place_order, place_order)

        assert outcomes == ['ValidationError', 'ok']
        assert Order.objects.count() == 1
        product.refresh_from_db()
        assert product.quantity == 8


class TestStatusChangeConcurrency:
    def test_buyer_cancel_and_seller_confirm_cannot_both_win(self):
        order = OrderFactory()
        PaymentFactory(order=order)
        OrderItemFactory(order=order, quantity=1)

        outcomes = run_in_parallel(
            lambda: services.change_status(
                order.pk,
                Order.Status.CANCELLED,
                order.buyer,
                Order.BUYER_TRANSITIONS,
            ),
            lambda: services.change_status(
                order.pk,
                Order.Status.CONFIRMED,
                order.seller,
                Order.SELLER_TRANSITIONS,
            ),
        )

        assert outcomes == ['ValidationError', 'ok']
        order.refresh_from_db()
        assert order.status_history.count() == 1
