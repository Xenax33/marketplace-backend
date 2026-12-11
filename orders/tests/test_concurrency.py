from decimal import Decimal

import pytest

from cart.tests.factories import CartItemFactory
from core.tests.helpers import run_in_parallel
from orders.models import Order
from orders.tests.factories import (
    OrderFactory,
    OrderItemFactory,
    PaymentFactory,
)
from products.models import Product
from products.serializers import MAX_PRODUCT_IMAGES, ProductImageSerializer
from products.tests.factories import ProductFactory, ProductImageFactory
from reviews.services import create_review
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
            lambda: Order.objects.get(pk=order.pk).change_status(
                Order.Status.CANCELLED,
                order.buyer,
                Order.BUYER_TRANSITIONS,
            ),
            lambda: Order.objects.get(pk=order.pk).change_status(
                Order.Status.CONFIRMED,
                order.seller,
                Order.SELLER_TRANSITIONS,
            ),
        )

        assert outcomes == ['ValidationError', 'ok']
        order.refresh_from_db()
        assert order.status_history.count() == 1


class TestReviewConcurrency:
    def test_double_submitted_review_creates_one_review(self):
        order = OrderFactory(status=Order.Status.DELIVERED)

        def leave_review():
            create_review(order, 5, 'Great seller.')

        outcomes = run_in_parallel(leave_review, leave_review)

        assert outcomes == ['ValidationError', 'ok']
        assert order.reviews.count() == 1


class TestImageUploadConcurrency:
    def test_parallel_image_uploads_respect_the_limit(self):
        product = ProductFactory()
        ProductImageFactory.create_batch(
            MAX_PRODUCT_IMAGES - 1, product=product
        )

        def upload():
            ProductImageSerializer().create(
                {'product': product, 'image': 'image/upload/v1/test/new.png'}
            )

        outcomes = run_in_parallel(upload, upload)

        assert outcomes == ['ValidationError', 'ok']
        assert product.images.count() == MAX_PRODUCT_IMAGES
