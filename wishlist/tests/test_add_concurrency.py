import pytest

from core.tests.helpers import run_in_parallel
from products.tests.factories import ProductFactory
from users.tests.factories import UserFactory
from wishlist.models import WishlistItem

pytestmark = pytest.mark.django_db(transaction=True)


class TestAddToWishlistConcurrency:
    @pytest.fixture(autouse=True)
    def set_up(self):
        self.user = UserFactory()

    def test_parallel_adds_leave_one_row(self):
        product = ProductFactory()

        outcomes = run_in_parallel(
            *[lambda: WishlistItem.objects.add(self.user, product)] * 2
        )

        assert outcomes == ['ok', 'ok']
        assert WishlistItem.objects.filter(user=self.user).count() == 1
