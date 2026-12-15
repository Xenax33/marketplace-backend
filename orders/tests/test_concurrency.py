import threading
from decimal import Decimal

import pytest
from django.db import connection

from cart.tests.factories import CartItemFactory
from orders import services
from orders.models import Order
from products.models import Product
from products.tests.factories import ProductFactory
from users.tests.factories import AddressFactory, UserFactory

pytestmark = pytest.mark.django_db(transaction=True)

TEST_CARD = {'number': '4242424242424242'}


def run_at_the_same_time(*jobs):
    barrier = threading.Barrier(len(jobs))
    outcomes = []

    def worker(job):
        try:
            barrier.wait()
            job()
            outcomes.append('order')
        except Exception as error:
            outcomes.append(type(error).__name__)
        finally:
            connection.close()

    threads = [threading.Thread(target=worker, args=(job,)) for job in jobs]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return sorted(outcomes)


class TestCheckoutConcurrency:
    def test_two_buyers_cannot_both_buy_the_last_unit(self):
        product = ProductFactory(quantity=1, price=Decimal('50.00'))
        jobs = []
        for buyer in UserFactory.create_batch(2):
            CartItemFactory(user=buyer, product=product)
            address = AddressFactory(user=buyer)
            jobs.append(
                lambda buyer=buyer, address=address: services.checkout(
                    buyer, address, 'card', Decimal('50.00'), TEST_CARD
                )
            )

        outcomes = run_at_the_same_time(*jobs)

        assert outcomes.count('order') == 1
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
        address = AddressFactory(user=buyer)

        def place_order():
            services.checkout(
                buyer, address, 'card', Decimal('40.00'), TEST_CARD
            )

        outcomes = run_at_the_same_time(place_order, place_order)

        assert outcomes == ['ValidationError', 'order']
        assert Order.objects.count() == 1
        product.refresh_from_db()
        assert product.quantity == 8
