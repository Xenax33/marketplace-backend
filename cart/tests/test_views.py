import pytest
from django.urls import reverse
from rest_framework import status

from cart.models import CartItem
from cart.tests.factories import CartItemFactory
from products.models import Product
from products.tests.factories import ProductFactory, ProductImageFactory

pytestmark = pytest.mark.django_db

CART_URL = reverse('cart_detail')
ADD_URL = reverse('cart_item_create')


class CartAPITest:
    def item_url(self, item):
        return reverse('cart_item_detail', args=[item.pk])

    def add(self, client, product, quantity=None):
        payload = {'product': product.pk}
        if quantity is not None:
            payload['quantity'] = quantity
        return client.post(ADD_URL, payload)


class TestCart(CartAPITest):
    def test_returns_cart_grouped_by_seller(self, auth_client, user):
        item = CartItemFactory(
            user=user, quantity=2, product=ProductFactory(quantity=5)
        )

        response = auth_client.get(CART_URL)

        assert response.status_code == status.HTTP_200_OK
        [seller_cart] = response.data['sellers']
        assert seller_cart['seller']['username'] == (
            item.product.seller.username
        )
        [cart_item] = seller_cart['items']
        assert cart_item['quantity'] == 2
        assert cart_item['is_available'] is True
        assert cart_item['unavailable_reason'] is None
        assert cart_item['product']['id'] == item.product_id
        assert response.data['item_count'] == 2

    def test_cover_image_is_an_absolute_url(self, auth_client, user):
        item = CartItemFactory(user=user)
        cover = ProductImageFactory(product=item.product, position=0)
        ProductImageFactory(product=item.product, position=1)

        response = auth_client.get(CART_URL)

        cart_product = response.data['sellers'][0]['items'][0]['product']
        assert cart_product['cover_image'] == (
            f'http://testserver{cover.image.url}'
        )

    def test_cover_image_is_null_without_images(self, auth_client, user):
        CartItemFactory(user=user)

        response = auth_client.get(CART_URL)

        cart_product = response.data['sellers'][0]['items'][0]['product']
        assert cart_product['cover_image'] is None

    def test_query_count_does_not_grow_with_items(
        self, auth_client, user, django_assert_num_queries
    ):
        for _ in range(4):
            item = CartItemFactory(user=user)
            ProductImageFactory(product=item.product)

        with django_assert_num_queries(2):
            auth_client.get(CART_URL)

    def test_requires_authentication(self, api_client):
        response = api_client.get(CART_URL)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


class TestAddToCart(CartAPITest):
    def test_adds_product_with_default_quantity(self, auth_client, user):
        product = ProductFactory(quantity=3)

        response = self.add(auth_client, product)

        assert response.status_code == status.HTTP_201_CREATED
        item = CartItem.objects.get(user=user)
        assert (item.product, item.quantity) == (product, 1)

    def test_adding_again_increases_quantity(self, auth_client, user):
        product = ProductFactory(quantity=5)

        self.add(auth_client, product, 2)
        response = self.add(auth_client, product, 3)

        assert response.status_code == status.HTTP_201_CREATED
        assert CartItem.objects.get(user=user).quantity == 5

    def test_rejects_more_than_stock(self, auth_client, user):
        product = ProductFactory(quantity=3)
        CartItemFactory(user=user, product=product, quantity=2)

        response = self.add(auth_client, product, 2)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Only 3 available (2 already' in str(response.data['quantity'])

    def test_rejects_own_product(self, auth_client, user):
        response = self.add(auth_client, ProductFactory(seller=user))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'your own product' in str(response.data['product'])

    @pytest.mark.parametrize(
        'product_kwargs',
        [{'status': Product.Status.HIDDEN}, {'quantity': 0}],
    )
    def test_rejects_unavailable_product(self, auth_client, product_kwargs):
        response = self.add(auth_client, ProductFactory(**product_kwargs))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'not available' in str(response.data['product'])

    def test_rejects_deleted_product(self, auth_client):
        product = ProductFactory()
        product.delete()

        response = self.add(auth_client, product)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'product' in response.data

    @pytest.mark.parametrize('quantity', [0, -1, 'abc'])
    def test_rejects_invalid_quantity(self, auth_client, quantity):
        response = self.add(auth_client, ProductFactory(), quantity)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'quantity'}
        assert not CartItem.objects.exists()

    def test_accepts_exactly_the_available_stock(self, auth_client, user):
        response = self.add(auth_client, ProductFactory(quantity=3), 3)

        assert response.status_code == status.HTTP_201_CREATED
        assert CartItem.objects.get(user=user).quantity == 3

    @pytest.mark.parametrize('product_id', [999999, 'abc', ''])
    def test_rejects_invalid_product(self, auth_client, product_id):
        response = auth_client.post(ADD_URL, {'product': product_id})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'product'}

    def test_requires_product(self, auth_client):
        response = auth_client.post(ADD_URL, {'quantity': 1})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'product'}

    @pytest.mark.parametrize(
        'make_unavailable',
        [
            lambda product: product.seller.soft_delete(),
            lambda product: product.category.soft_delete(),
        ],
    )
    def test_rejects_product_of_hidden_seller_or_category(
        self, auth_client, make_unavailable
    ):
        product = ProductFactory()
        make_unavailable(product)

        response = self.add(auth_client, product)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'product' in response.data

    def test_requires_authentication(self, api_client):
        response = self.add(api_client, ProductFactory())

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        assert not CartItem.objects.exists()

    def test_readding_after_removal_creates_new_item(self, auth_client, user):
        product = ProductFactory(quantity=5)
        CartItemFactory(user=user, product=product, quantity=4).delete()

        response = self.add(auth_client, product, 1)

        assert response.status_code == status.HTTP_201_CREATED
        assert CartItem.objects.get(user=user).quantity == 1


class TestUpdateCartItem(CartAPITest):
    def test_sets_quantity(self, auth_client, user):
        item = CartItemFactory(user=user, product=ProductFactory(quantity=5))

        response = auth_client.patch(self.item_url(item), {'quantity': 4})

        assert response.status_code == status.HTTP_200_OK
        assert response.data['quantity'] == 4
        item.refresh_from_db()
        assert item.quantity == 4

    def test_rejects_more_than_stock(self, auth_client, user):
        item = CartItemFactory(user=user, product=ProductFactory(quantity=2))

        response = auth_client.patch(self.item_url(item), {'quantity': 3})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Only 2 available' in str(response.data['quantity'])

    def test_put_is_not_allowed(self, auth_client, user):
        item = CartItemFactory(user=user)

        response = auth_client.put(self.item_url(item), {'quantity': 1})

        assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

    def test_delete_soft_deletes(self, auth_client, user):
        item = CartItemFactory(user=user)

        response = auth_client.delete(self.item_url(item))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert CartItem.all_objects.get(pk=item.pk).is_deleted

    def test_other_users_item_returns_404(self, auth_client):
        item = CartItemFactory(quantity=1)

        responses = [
            auth_client.patch(self.item_url(item), {'quantity': 2}),
            auth_client.delete(self.item_url(item)),
        ]

        assert all(
            response.status_code == status.HTTP_404_NOT_FOUND
            for response in responses
        )
        item.refresh_from_db()
        assert item.quantity == 1
        assert not item.is_deleted

    @pytest.mark.parametrize('quantity', [0, -1, 'abc'])
    def test_rejects_invalid_quantity(self, auth_client, user, quantity):
        item = CartItemFactory(user=user, quantity=1)

        response = auth_client.patch(
            self.item_url(item), {'quantity': quantity}
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        item.refresh_from_db()
        assert item.quantity == 1

    def test_accepts_exactly_the_available_stock(self, auth_client, user):
        item = CartItemFactory(user=user, product=ProductFactory(quantity=4))

        response = auth_client.patch(self.item_url(item), {'quantity': 4})

        assert response.status_code == status.HTTP_200_OK

    def test_removed_item_returns_404(self, auth_client, user):
        item = CartItemFactory(user=user)
        item.delete()

        response = auth_client.patch(self.item_url(item), {'quantity': 2})

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_requires_authentication(self, api_client):
        item = CartItemFactory(quantity=1)

        response = api_client.patch(self.item_url(item), {'quantity': 2})

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        item.refresh_from_db()
        assert item.quantity == 1
