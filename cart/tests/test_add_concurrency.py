import pytest

from cart.models import CartItem
from core.tests.helpers import run_in_parallel
from products.tests.factories import ProductFactory
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db(transaction=True)


class TestAddToCartConcurrency:
    @pytest.fixture(autouse=True)
    def set_up(self):
        self.user = UserFactory()

    def add_twice_in_parallel(self, product, quantity):
        return run_in_parallel(
            *[lambda: CartItem.objects.add(self.user, product, quantity)] * 2
        )

    def test_parallel_adds_within_stock_merge_into_one_row(self):
        outcomes = self.add_twice_in_parallel(
            ProductFactory(quantity=5), quantity=1
        )

        assert outcomes == ['ok', 'ok']
        [item] = CartItem.objects.filter(user=self.user)
        assert item.quantity == 2

    def test_parallel_adds_cannot_exceed_stock(self):
        outcomes = self.add_twice_in_parallel(
            ProductFactory(quantity=3), quantity=2
        )

        assert outcomes == ['ValidationError', 'ok']
        [item] = CartItem.objects.filter(user=self.user)
        assert item.quantity == 2
