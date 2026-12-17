import pytest

from products.models import Product
from products.tests.factories import ProductFactory
from wishlist.models import WishlistItem
from wishlist.tests.factories import WishlistItemFactory

pytestmark = pytest.mark.django_db

UNAVAILABLE = WishlistItem.UnavailableReason.UNAVAILABLE
SOLD_OUT = WishlistItem.UnavailableReason.SOLD_OUT


class TestUnavailableReason:
    def test_active_product_is_available(self):
        item = WishlistItemFactory()

        assert item.unavailable_reason is None
        assert item.is_available is True

    def test_sold_out_product(self):
        item = WishlistItemFactory(product=ProductFactory(quantity=0))

        assert item.unavailable_reason == SOLD_OUT
        assert item.is_available is False

    def test_hidden_product(self):
        item = WishlistItemFactory(
            product=ProductFactory(status=Product.Status.HIDDEN)
        )

        assert item.unavailable_reason == UNAVAILABLE

    def test_hidden_and_sold_out_product_is_unavailable(self):
        item = WishlistItemFactory(
            product=ProductFactory(status=Product.Status.HIDDEN, quantity=0)
        )

        assert item.unavailable_reason == UNAVAILABLE

    @pytest.mark.parametrize(
        'make_unavailable',
        [
            lambda product: product.seller.delete(),
            lambda product: product.category.delete(),
        ],
        ids=['deleted seller', 'deleted category'],
    )
    def test_deleted_seller_or_category(self, make_unavailable):
        item = WishlistItemFactory()
        make_unavailable(item.product)

        item.product.refresh_from_db()
        item.product.seller.refresh_from_db()
        item.product.category.refresh_from_db()

        assert item.unavailable_reason == UNAVAILABLE

    def test_banned_seller(self):
        item = WishlistItemFactory()
        item.product.seller.is_active = False

        assert item.unavailable_reason == UNAVAILABLE


class TestProductSoftDelete:
    def test_deleting_a_product_removes_it_from_wishlists(self):
        item = WishlistItemFactory()

        item.product.delete()

        assert not WishlistItem.objects.filter(pk=item.pk).exists()
        assert WishlistItem.all_objects.get(pk=item.pk).is_deleted


class TestStr:
    def test_names_product_and_user(self):
        item = WishlistItemFactory()

        assert str(item) == (
            f'Product {item.product_id} in wishlist of {item.user_id}'
        )
