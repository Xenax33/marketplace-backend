import pytest
from django.urls import reverse
from rest_framework import status

from cart.models import CartItem
from cart.tests.factories import CartItemFactory
from listings.models import Listing
from listings.tests.factories import ListingFactory, ListingImageFactory

pytestmark = pytest.mark.django_db

CART_URL = reverse('cart_detail')
ADD_URL = reverse('cart_item_create')


def item_url(item):
    return reverse('cart_item_detail', args=[item.pk])


def add(client, listing, quantity=None):
    payload = {'listing': listing.pk}
    if quantity is not None:
        payload['quantity'] = quantity
    return client.post(ADD_URL, payload)


class TestCart:
    def test_returns_cart_grouped_by_seller(self, auth_client, user):
        item = CartItemFactory(
            user=user, quantity=2, listing=ListingFactory(quantity=5)
        )

        response = auth_client.get(CART_URL)

        assert response.status_code == status.HTTP_200_OK
        [seller_cart] = response.data['sellers']
        assert seller_cart['seller']['username'] == (
            item.listing.seller.username
        )
        [cart_item] = seller_cart['items']
        assert cart_item['quantity'] == 2
        assert cart_item['is_available'] is True
        assert cart_item['unavailable_reason'] is None
        assert cart_item['listing']['id'] == item.listing_id
        assert response.data['item_count'] == 2

    def test_query_count_does_not_grow_with_items(
        self, auth_client, user, django_assert_num_queries
    ):
        for _ in range(4):
            item = CartItemFactory(user=user)
            ListingImageFactory(listing=item.listing)

        with django_assert_num_queries(2):
            auth_client.get(CART_URL)

    def test_requires_authentication(self, api_client):
        response = api_client.get(CART_URL)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


class TestAddToCart:
    def test_adds_listing_with_default_quantity(self, auth_client, user):
        listing = ListingFactory(quantity=3)

        response = add(auth_client, listing)

        assert response.status_code == status.HTTP_201_CREATED
        item = CartItem.objects.get(user=user)
        assert (item.listing, item.quantity) == (listing, 1)

    def test_adding_again_increases_quantity(self, auth_client, user):
        listing = ListingFactory(quantity=5)

        add(auth_client, listing, 2)
        response = add(auth_client, listing, 3)

        assert response.status_code == status.HTTP_201_CREATED
        assert CartItem.objects.get(user=user).quantity == 5

    def test_rejects_more_than_stock(self, auth_client, user):
        listing = ListingFactory(quantity=3)
        CartItemFactory(user=user, listing=listing, quantity=2)

        response = add(auth_client, listing, 2)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Only 3 available (2 already' in str(response.data['quantity'])

    def test_rejects_own_listing(self, auth_client, user):
        response = add(auth_client, ListingFactory(seller=user))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'your own listing' in str(response.data['listing'])

    @pytest.mark.parametrize(
        'listing_kwargs',
        [{'status': Listing.Status.HIDDEN}, {'quantity': 0}],
    )
    def test_rejects_unavailable_listing(self, auth_client, listing_kwargs):
        response = add(auth_client, ListingFactory(**listing_kwargs))

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'not available' in str(response.data['listing'])

    def test_rejects_deleted_listing(self, auth_client):
        listing = ListingFactory()
        listing.delete()

        response = add(auth_client, listing)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'listing' in response.data

    def test_rejects_zero_quantity(self, auth_client):
        response = add(auth_client, ListingFactory(), 0)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'quantity' in response.data

    def test_readding_after_removal_creates_new_item(self, auth_client, user):
        listing = ListingFactory(quantity=5)
        CartItemFactory(user=user, listing=listing, quantity=4).delete()

        response = add(auth_client, listing, 1)

        assert response.status_code == status.HTTP_201_CREATED
        assert CartItem.objects.get(user=user).quantity == 1


class TestUpdateCartItem:
    def test_sets_quantity(self, auth_client, user):
        item = CartItemFactory(user=user, listing=ListingFactory(quantity=5))

        response = auth_client.patch(item_url(item), {'quantity': 4})

        assert response.status_code == status.HTTP_200_OK
        assert response.data['quantity'] == 4
        item.refresh_from_db()
        assert item.quantity == 4

    def test_rejects_more_than_stock(self, auth_client, user):
        item = CartItemFactory(user=user, listing=ListingFactory(quantity=2))

        response = auth_client.patch(item_url(item), {'quantity': 3})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Only 2 available' in str(response.data['quantity'])

    def test_put_is_not_allowed(self, auth_client, user):
        item = CartItemFactory(user=user)

        response = auth_client.put(item_url(item), {'quantity': 1})

        assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

    def test_delete_soft_deletes(self, auth_client, user):
        item = CartItemFactory(user=user)

        response = auth_client.delete(item_url(item))

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert CartItem.all_objects.get(pk=item.pk).is_deleted

    def test_other_users_item_returns_404(self, auth_client):
        item = CartItemFactory(quantity=1)

        responses = [
            auth_client.patch(item_url(item), {'quantity': 2}),
            auth_client.delete(item_url(item)),
        ]

        assert all(
            response.status_code == status.HTTP_404_NOT_FOUND
            for response in responses
        )
        item.refresh_from_db()
        assert item.quantity == 1
        assert not item.is_deleted
