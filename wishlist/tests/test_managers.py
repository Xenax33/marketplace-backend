import pytest

from products.tests.factories import ProductFactory
from users.tests.factories import UserFactory
from wishlist.models import WishlistItem
from wishlist.tests.factories import WishlistItemFactory

pytestmark = pytest.mark.django_db


class TestWishlistItemAdd:
    def test_creates_a_row_for_a_new_product(self, user):
        product = ProductFactory()

        item = WishlistItem.objects.add(user, product)

        assert item.user == user
        assert item.product == product
        assert WishlistItem.objects.count() == 1

    def test_adding_again_returns_the_same_row(self, user):
        product = ProductFactory()
        first = WishlistItem.objects.add(user, product)

        second = WishlistItem.objects.add(user, product)

        assert second.pk == first.pk
        assert WishlistItem.objects.count() == 1

    def test_other_users_rows_are_separate(self, user):
        product = ProductFactory()
        WishlistItemFactory(user=UserFactory(), product=product)

        WishlistItem.objects.add(user, product)

        assert WishlistItem.objects.filter(product=product).count() == 2

    def test_soft_deleted_row_starts_a_new_one(self, user):
        removed = WishlistItemFactory(user=user)
        removed.delete()

        item = WishlistItem.objects.add(user, removed.product)

        assert item.pk != removed.pk
        assert WishlistItem.all_objects.filter(user=user).count() == 2
        assert WishlistItem.objects.filter(user=user).count() == 1


class TestWithProductDetails:
    def test_leaves_out_deleted_products(self, user):
        kept = WishlistItemFactory(user=user)
        gone = WishlistItemFactory(user=user)
        gone.product.delete()

        items = WishlistItem.objects.filter(user=user).with_product_details()

        assert list(items) == [kept]
