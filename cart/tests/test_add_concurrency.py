import threading

import pytest
from django.db import connection
from rest_framework.exceptions import ValidationError

from cart.models import CartItem
from cart.services import add_to_cart
from products.tests.factories import ProductFactory
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db(transaction=True)


def add_in_parallel(user, product, quantity, count=2):
    barrier = threading.Barrier(count)
    outcomes = []

    def add():
        try:
            barrier.wait()
            add_to_cart(user, product, quantity)
            outcomes.append('added')
        except ValidationError:
            outcomes.append('rejected')
        finally:
            connection.close()

    threads = [threading.Thread(target=add) for _ in range(count)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    return sorted(outcomes)


class TestAddToCartConcurrency:
    def test_parallel_adds_within_stock_merge_into_one_row(self):
        user = UserFactory()
        product = ProductFactory(quantity=5)

        outcomes = add_in_parallel(user, product, quantity=1)

        assert outcomes == ['added', 'added']
        [item] = CartItem.objects.filter(user=user)
        assert item.quantity == 2

    def test_parallel_adds_cannot_exceed_stock(self):
        user = UserFactory()
        product = ProductFactory(quantity=3)

        outcomes = add_in_parallel(user, product, quantity=2)

        assert outcomes == ['added', 'rejected']
        [item] = CartItem.objects.filter(user=user)
        assert item.quantity == 2
