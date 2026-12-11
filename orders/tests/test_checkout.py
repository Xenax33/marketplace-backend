from decimal import Decimal

import pytest
from django.urls import reverse
from rest_framework import status

from cart.models import CartItem
from cart.tests.factories import CartItemFactory
from listings.models import Listing
from listings.tests.factories import ListingFactory
from orders import services
from orders.models import Order, OrderItem, OrderStatusHistory
from payments.models import Payment
from users.tests.factories import AddressFactory, UserFactory

pytestmark = pytest.mark.django_db

CHECKOUT_URL = reverse('checkout')
TEST_CARD = {
    'number': '4242 4242 4242 4242',
    'exp_month': 12,
    'exp_year': 2099,
    'cvc': '123',
}


@pytest.fixture
def address(user):
    return AddressFactory(user=user, city='Lahore', country='PK')


def add_to_cart(user, price='10.00', quantity=1, stock=5, seller=None):
    listing = ListingFactory(
        price=Decimal(price),
        quantity=stock,
        **({'seller': seller} if seller else {}),
    )
    return CartItemFactory(user=user, listing=listing, quantity=quantity)


def checkout(client, address, expected_total, method='card', card=None):
    payload = {
        'address': address.pk,
        'payment_method': method,
        'expected_total': expected_total,
    }
    if method == 'card':
        payload['card'] = card or TEST_CARD
    return client.post(CHECKOUT_URL, payload, format='json')


class TestSuccessfulCheckout:
    def test_creates_one_order_per_seller(self, auth_client, user, address):
        first_seller, second_seller = UserFactory.create_batch(2)
        add_to_cart(user, '10.00', quantity=2, seller=first_seller)
        add_to_cart(user, '5.50', seller=first_seller)
        add_to_cart(user, '100.00', seller=second_seller)

        response = checkout(auth_client, address, '125.50')

        assert response.status_code == status.HTTP_201_CREATED
        orders = response.data['orders']
        assert [order['seller']['username'] for order in orders] == [
            first_seller.username,
            second_seller.username,
        ]
        assert [order['total_amount'] for order in orders] == [
            '25.50',
            '100.00',
        ]
        assert Order.objects.filter(buyer=user).count() == 2

    def test_order_snapshots_items_and_address(
        self, auth_client, user, address
    ):
        item = add_to_cart(user, '40.00', quantity=2)

        response = checkout(auth_client, address, '80.00')

        [order] = response.data['orders']
        assert order['status'] == Order.Status.PENDING
        assert order['shipping_address']['city'] == 'Lahore'
        assert order['shipping_address']['country'] == 'PK'
        [order_item] = order['items']
        assert order_item['listing_title'] == item.listing.title
        assert order_item['unit_price'] == '40.00'
        assert order_item['quantity'] == 2

    def test_snapshots_survive_later_changes(self, auth_client, user, address):
        item = add_to_cart(user, '40.00')
        original_title = item.listing.title
        checkout(auth_client, address, '40.00')

        item.listing.price = Decimal('99.00')
        item.listing.title = 'Renamed'
        item.listing.save(update_fields=['price', 'title'])
        address.city = 'Karachi'
        address.save(update_fields=['city'])

        order_item = OrderItem.objects.get()
        assert order_item.unit_price == Decimal('40.00')
        assert order_item.listing_title == original_title
        assert Order.objects.get().shipping_city == 'Lahore'

    def test_card_payment_is_paid_and_stores_only_last4(
        self, auth_client, user, address
    ):
        add_to_cart(user, '10.00', seller=UserFactory())
        add_to_cart(user, '20.00', seller=UserFactory())

        response = checkout(auth_client, address, '30.00')

        payments = [order['payment'] for order in response.data['orders']]
        assert {payment['status'] for payment in payments} == {'paid'}
        assert {payment['card_last4'] for payment in payments} == {'4242'}
        assert payments[0]['transaction_id'].startswith('mock_')
        assert payments[0]['transaction_id'] == payments[1]['transaction_id']
        assert payments[0]['paid_at'] is not None

    def test_cash_on_delivery_payment_is_pending(
        self, auth_client, user, address
    ):
        add_to_cart(user, '10.00')

        response = checkout(auth_client, address, '10.00', method='cod')

        payment = response.data['orders'][0]['payment']
        assert payment['method'] == 'cod'
        assert payment['status'] == 'pending'
        assert payment['card_last4'] == ''
        assert payment['paid_at'] is None

    def test_reduces_stock_and_marks_sold_out(
        self, auth_client, user, address
    ):
        partial = add_to_cart(user, '10.00', quantity=2, stock=5)
        everything = add_to_cart(user, '10.00', quantity=3, stock=3)

        checkout(auth_client, address, '50.00')

        partial.listing.refresh_from_db()
        everything.listing.refresh_from_db()
        assert partial.listing.quantity == 3
        assert partial.listing.status == Listing.Status.ACTIVE
        assert everything.listing.quantity == 0
        assert everything.listing.status == Listing.Status.SOLD_OUT

    def test_records_creation_in_status_history(
        self, auth_client, user, address
    ):
        add_to_cart(user)

        response = checkout(auth_client, address, '10.00')

        [history] = response.data['orders'][0]['status_history']
        assert history['from_status'] == ''
        assert history['to_status'] == Order.Status.PENDING
        assert history['changed_by'] == user.username

    def test_empties_checked_out_items_but_keeps_unavailable_ones(
        self, auth_client, user, address
    ):
        bought = add_to_cart(user, '10.00')
        unavailable = add_to_cart(user, '20.00', quantity=9, stock=1)

        response = checkout(auth_client, address, '10.00')

        assert response.status_code == status.HTTP_201_CREATED
        assert CartItem.all_objects.get(pk=bought.pk).is_deleted
        assert CartItem.objects.filter(pk=unavailable.pk).exists()
        assert OrderItem.objects.get().listing == bought.listing


class TestRejectedCheckout:
    def test_declined_card_creates_nothing(self, auth_client, user, address):
        item = add_to_cart(user, '10.00', stock=1)

        response = checkout(
            auth_client,
            address,
            '10.00',
            card={**TEST_CARD, 'number': '4000 0000 0000 0002'},
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'declined' in str(response.data['card'])
        assert not Order.objects.exists()
        item.listing.refresh_from_db()
        assert item.listing.quantity == 1
        assert CartItem.objects.filter(pk=item.pk).exists()

    def test_changed_price_returns_409_and_creates_nothing(
        self, auth_client, user, address
    ):
        add_to_cart(user, '10.00')

        response = checkout(auth_client, address, '9.00')

        assert response.status_code == status.HTTP_409_CONFLICT
        assert 'Prices changed' in str(response.data['detail'])
        assert not Order.objects.exists()

    def test_stock_taken_during_checkout_returns_409(
        self, auth_client, user, address, monkeypatch
    ):
        item = add_to_cart(user, '10.00', quantity=2, stock=2)
        real_lock = services.lock_listings

        def lock_after_someone_else_bought(listing_ids):
            Listing.objects.filter(pk=item.listing_id).update(quantity=1)
            return real_lock(listing_ids)

        monkeypatch.setattr(
            services, 'lock_listings', lock_after_someone_else_bought
        )

        response = checkout(auth_client, address, '20.00')

        assert response.status_code == status.HTTP_409_CONFLICT
        assert not Order.objects.exists()
        assert CartItem.objects.filter(pk=item.pk).exists()

    def test_duplicate_rows_cannot_exceed_stock(
        self, auth_client, user, address
    ):
        item = add_to_cart(user, '10.00', quantity=2, stock=3)
        CartItemFactory(user=user, listing=item.listing, quantity=2)

        response = checkout(auth_client, address, '40.00')

        assert response.status_code == status.HTTP_409_CONFLICT
        item.listing.refresh_from_db()
        assert item.listing.quantity == 3

    def test_empty_cart_returns_400(self, auth_client, address):
        response = checkout(auth_client, address, '0.00')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'nothing to check out' in str(response.data)

    def test_only_unavailable_items_returns_400(
        self, auth_client, user, address
    ):
        add_to_cart(user, '10.00', quantity=9, stock=1)

        response = checkout(auth_client, address, '0.00')

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_other_users_address_is_rejected(self, auth_client, user):
        add_to_cart(user)

        response = checkout(auth_client, AddressFactory(), '10.00')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'address' in response.data

    def test_card_method_requires_card(self, auth_client, user, address):
        add_to_cart(user)

        response = auth_client.post(
            CHECKOUT_URL,
            {
                'address': address.pk,
                'payment_method': 'card',
                'expected_total': '10.00',
            },
            format='json',
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'required' in str(response.data['card'])

    @pytest.mark.parametrize(
        ('card_field', 'value', 'message'),
        [
            ('number', '4242', 'valid card number'),
            ('number', '4242-abcd-4242-4242', 'valid card number'),
            ('exp_month', 13, 'less than or equal to 12'),
            ('exp_year', 2001, 'expired'),
            ('cvc', '12', '3 or 4 digit'),
        ],
    )
    def test_rejects_malformed_card(
        self, auth_client, user, address, card_field, value, message
    ):
        add_to_cart(user)

        response = checkout(
            auth_client,
            address,
            '10.00',
            card={**TEST_CARD, card_field: value},
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert message in str(response.data['card'])
        assert not Payment.objects.exists()

    def test_requires_authentication(self, api_client):
        response = api_client.post(CHECKOUT_URL, {})

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


def test_history_row_belongs_to_order(auth_client, user, address):
    add_to_cart(user)

    checkout(auth_client, address, '10.00')

    history = OrderStatusHistory.objects.get()
    assert history.order == Order.objects.get()
    assert str(history) == f'Order {history.order_id}: created -> pending'
