from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework import status

from products.models import Product
from products.tests.factories import ProductFactory, ProductImageFactory
from users.tests.factories import UserFactory
from wishlist.models import WishlistItem
from wishlist.tests.factories import WishlistItemFactory

pytestmark = pytest.mark.django_db

WISHLIST_URL = reverse('wishlist_item_list_create')


class WishlistAPITest:
    def remove_url(self, product):
        return reverse('wishlist_item_destroy', args=[product.pk])

    def product_ids(self, response):
        return [item['product']['id'] for item in response.data['results']]


class TestWishlistList(WishlistAPITest):
    def test_returns_items_with_product_and_seller(self, auth_client, user):
        product = ProductFactory(price=Decimal('25.50'))
        cover = ProductImageFactory(product=product, position=0)
        WishlistItemFactory(user=user, product=product)

        response = auth_client.get(WISHLIST_URL)

        assert response.status_code == status.HTTP_200_OK
        [item] = response.data['results']
        assert item['product'] == {
            'id': product.pk,
            'title': product.title,
            'price': '25.50',
            'status': Product.Status.ACTIVE,
            'cover_image': f'http://testserver{cover.image.url}',
            'seller': {
                'username': product.seller.username,
                'avatar': None,
            },
        }
        assert item['is_available'] is True
        assert item['unavailable_reason'] is None
        assert 'id' not in item

    def test_lists_only_mine_newest_first(self, auth_client, user):
        older = WishlistItemFactory(user=user)
        newer = WishlistItemFactory(user=user)
        WishlistItemFactory()

        response = auth_client.get(WISHLIST_URL)

        assert self.product_ids(response) == [
            newer.product_id,
            older.product_id,
        ]

    def test_keeps_unavailable_items_with_a_reason(self, auth_client, user):
        WishlistItemFactory(user=user, product=ProductFactory(quantity=0))
        WishlistItemFactory(
            user=user, product=ProductFactory(status=Product.Status.HIDDEN)
        )

        response = auth_client.get(WISHLIST_URL)

        reasons = sorted(
            item['unavailable_reason'] for item in response.data['results']
        )
        assert reasons == ['sold_out', 'unavailable']
        assert not any(
            item['is_available'] for item in response.data['results']
        )

    def test_leaves_out_removed_items_and_deleted_products(
        self, auth_client, user
    ):
        WishlistItemFactory(user=user).delete()
        WishlistItemFactory(user=user).product.delete()

        response = auth_client.get(WISHLIST_URL)

        assert response.data['count'] == 0

    def test_query_count_does_not_grow_with_items(
        self, auth_client, user, django_assert_num_queries
    ):
        for _ in range(4):
            item = WishlistItemFactory(user=user)
            ProductImageFactory(product=item.product)

        with django_assert_num_queries(3):
            auth_client.get(WISHLIST_URL)

    def test_requires_authentication(self, api_client):
        response = api_client.get(WISHLIST_URL)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


class TestAddToWishlist(WishlistAPITest):
    def test_adds_a_product(self, auth_client, user):
        product = ProductFactory()

        response = auth_client.post(WISHLIST_URL, {'product': product.pk})

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['product']['id'] == product.pk
        assert response.data['is_available'] is True
        assert WishlistItem.objects.filter(user=user, product=product).exists()

    def test_adding_twice_keeps_one_item(self, auth_client, user):
        product = ProductFactory()
        auth_client.post(WISHLIST_URL, {'product': product.pk})

        response = auth_client.post(WISHLIST_URL, {'product': product.pk})

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['product']['id'] == product.pk
        assert WishlistItem.objects.filter(user=user).count() == 1

    def test_sold_out_product_can_be_saved(self, auth_client, user):
        product = ProductFactory(quantity=0)

        response = auth_client.post(WISHLIST_URL, {'product': product.pk})

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['unavailable_reason'] == 'sold_out'

    def test_rejects_own_product(self, auth_client, user):
        product = ProductFactory(seller=user)

        response = auth_client.post(WISHLIST_URL, {'product': product.pk})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data == {
            'product': ["You can't add your own product to your wishlist."]
        }

    @pytest.mark.parametrize(
        'make_product',
        [
            lambda: ProductFactory(status=Product.Status.HIDDEN),
            lambda: ProductFactory(seller=UserFactory(is_active=False)),
        ],
        ids=['hidden', 'banned seller'],
    )
    def test_rejects_products_that_are_not_viewable(
        self, auth_client, make_product
    ):
        product = make_product()

        response = auth_client.post(WISHLIST_URL, {'product': product.pk})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'product' in response.data
        assert not WishlistItem.objects.exists()

    def test_rejects_deleted_product(self, auth_client):
        product = ProductFactory()
        product.delete()

        response = auth_client.post(WISHLIST_URL, {'product': product.pk})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'product' in response.data

    @pytest.mark.parametrize(
        'payload',
        [{}, {'product': ''}, {'product': 'abc'}, {'product': 999999}],
        ids=['missing', 'blank', 'not a number', 'unknown id'],
    )
    def test_rejects_invalid_product(self, auth_client, payload):
        response = auth_client.post(WISHLIST_URL, payload)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'product' in response.data

    def test_requires_authentication(self, api_client):
        product = ProductFactory()

        response = api_client.post(WISHLIST_URL, {'product': product.pk})

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert not WishlistItem.objects.exists()


class TestRemoveFromWishlist(WishlistAPITest):
    def test_removes_by_product_id(self, auth_client, user):
        item = WishlistItemFactory(user=user)

        response = auth_client.delete(self.remove_url(item.product))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert not WishlistItem.objects.filter(pk=item.pk).exists()
        assert WishlistItem.all_objects.get(pk=item.pk).is_deleted

    def test_product_not_in_wishlist_returns_404(self, auth_client):
        response = auth_client.delete(self.remove_url(ProductFactory()))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_removing_twice_returns_404(self, auth_client, user):
        item = WishlistItemFactory(user=user)
        auth_client.delete(self.remove_url(item.product))

        response = auth_client.delete(self.remove_url(item.product))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_cannot_remove_another_users_item(self, auth_client):
        item = WishlistItemFactory()

        response = auth_client.delete(self.remove_url(item.product))

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert WishlistItem.objects.filter(pk=item.pk).exists()

    def test_requires_authentication(self, api_client):
        item = WishlistItemFactory()

        response = api_client.delete(self.remove_url(item.product))

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    @pytest.mark.parametrize('method', ['get', 'put', 'patch'])
    def test_other_methods_are_not_allowed(self, auth_client, user, method):
        item = WishlistItemFactory(user=user)

        response = getattr(auth_client, method)(self.remove_url(item.product))

        assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED
