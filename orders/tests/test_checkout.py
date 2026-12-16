from decimal import Decimal

import pytest
import time_machine
from django.core.files.base import ContentFile
from django.urls import reverse
from rest_framework import status

from cart.models import CartItem
from cart.tests.factories import CartItemFactory
from orders.models import Order, OrderItem, OrderStatusHistory
from payments.models import Payment
from products.managers import ProductQuerySet
from products.models import Product
from products.tests.factories import ProductFactory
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


class CheckoutAPITest:
    def add_to_cart(
        self, user, price='10.00', quantity=1, stock=5, seller=None
    ):
        product = ProductFactory(
            price=Decimal(price),
            quantity=stock,
            **({'seller': seller} if seller else {}),
        )
        return CartItemFactory(user=user, product=product, quantity=quantity)

    def checkout(self, client, expected_total, method='card', card=None):
        payload = {
            'payment_method': method,
            'expected_total': expected_total,
        }
        if method == 'card':
            payload['card'] = card or TEST_CARD
        return client.post(CHECKOUT_URL, payload, format='json')


class TestSuccessfulCheckout(CheckoutAPITest):
    def test_creates_one_order_per_seller(self, auth_client, user, address):
        first_seller, second_seller = UserFactory.create_batch(2)
        self.add_to_cart(user, '10.00', quantity=2, seller=first_seller)
        self.add_to_cart(user, '5.50', seller=first_seller)
        self.add_to_cart(user, '100.00', seller=second_seller)

        response = self.checkout(auth_client, '125.50')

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
        item = self.add_to_cart(user, '40.00', quantity=2)

        response = self.checkout(auth_client, '80.00')

        [order] = response.data['orders']
        assert order['status'] == Order.Status.PENDING
        assert order['shipping_address']['city'] == 'Lahore'
        assert order['shipping_address']['country'] == 'PK'
        [order_item] = order['items']
        assert order_item['product_title'] == item.product.title
        assert order_item['unit_price'] == '40.00'
        assert order_item['quantity'] == 2

    def test_snapshots_survive_later_changes(self, auth_client, user, address):
        item = self.add_to_cart(user, '40.00')
        original_title = item.product.title
        self.checkout(auth_client, '40.00')

        item.product.price = Decimal('99.00')
        item.product.title = 'Renamed'
        item.product.save(update_fields=['price', 'title'])
        address.city = 'Karachi'
        address.save(update_fields=['city'])

        order_item = OrderItem.objects.get()
        assert order_item.unit_price == Decimal('40.00')
        assert order_item.product_title == original_title
        assert Order.objects.get().shipping_city == 'Lahore'

    def test_card_payment_is_paid_and_stores_only_last4(
        self, auth_client, user, address
    ):
        self.add_to_cart(user, '10.00', seller=UserFactory())
        self.add_to_cart(user, '20.00', seller=UserFactory())

        response = self.checkout(auth_client, '30.00')

        payments = [order['payment'] for order in response.data['orders']]
        assert {payment['status'] for payment in payments} == {'paid'}
        assert {payment['card_last4'] for payment in payments} == {'4242'}
        assert payments[0]['transaction_id'].startswith('mock_')
        assert payments[0]['transaction_id'] == payments[1]['transaction_id']
        assert payments[0]['paid_at'] is not None

    def test_cash_on_delivery_payment_is_pending(
        self, auth_client, user, address
    ):
        self.add_to_cart(user, '10.00')

        response = self.checkout(auth_client, '10.00', method='cod')

        payment = response.data['orders'][0]['payment']
        assert payment['method'] == 'cod'
        assert payment['status'] == 'pending'
        assert payment['card_last4'] == ''
        assert payment['paid_at'] is None

    def test_reduces_stock_and_marks_sold_out(
        self, auth_client, user, address
    ):
        partial = self.add_to_cart(user, '10.00', quantity=2, stock=5)
        everything = self.add_to_cart(user, '10.00', quantity=3, stock=3)

        self.checkout(auth_client, '50.00')

        partial.product.refresh_from_db()
        everything.product.refresh_from_db()
        assert partial.product.quantity == 3
        assert partial.product.status == Product.Status.ACTIVE
        assert everything.product.quantity == 0
        assert everything.product.status == Product.Status.SOLD_OUT

    def test_records_creation_in_status_history(
        self, auth_client, user, address
    ):
        self.add_to_cart(user)

        response = self.checkout(auth_client, '10.00')

        [history] = response.data['orders'][0]['status_history']
        assert history['from_status'] == ''
        assert history['to_status'] == Order.Status.PENDING
        assert history['changed_by'] == user.username

    def test_empties_checked_out_items_but_keeps_unavailable_ones(
        self, auth_client, user, address
    ):
        bought = self.add_to_cart(user, '10.00')
        unavailable = self.add_to_cart(user, '20.00', quantity=9, stock=1)

        response = self.checkout(auth_client, '10.00')

        assert response.status_code == status.HTTP_201_CREATED
        assert CartItem.all_objects.get(pk=bought.pk).is_deleted
        assert CartItem.objects.filter(pk=unavailable.pk).exists()
        assert OrderItem.objects.get().product == bought.product

    def test_history_row_belongs_to_order(self, auth_client, user, address):
        self.add_to_cart(user)

        self.checkout(auth_client, '10.00')

        history = OrderStatusHistory.objects.get()
        assert history.order == Order.objects.get()
        assert str(history) == f'Order {history.order_id}: created -> pending'

    def test_avatars_in_the_response_are_absolute_urls(
        self, auth_client, user, address
    ):
        seller = UserFactory()
        seller.avatar.save('seller.png', ContentFile(b'avatar'))
        self.add_to_cart(user, seller=seller)

        response = self.checkout(auth_client, '10.00')

        assert response.data['orders'][0]['seller']['avatar'] == (
            f'http://testserver{seller.avatar.url}'
        )

    def test_cash_on_delivery_ignores_card_details(
        self, auth_client, user, address
    ):
        self.add_to_cart(user)

        response = auth_client.post(
            CHECKOUT_URL,
            {
                'payment_method': 'cod',
                'card': {**TEST_CARD, 'number': '4000 0000 0000 0002'},
                'expected_total': '10.00',
            },
            format='json',
        )

        assert response.status_code == status.HTTP_201_CREATED
        payment = Payment.objects.get()
        assert payment.method == Payment.Method.COD
        assert payment.card_last4 == ''

    @pytest.mark.parametrize(
        'card',
        [
            {'number': '4242-4242-4242-4242'},
            {'number': '4242424242424242'},
            {'cvc': '1234'},
        ],
    )
    def test_accepts_test_card_variations(
        self, auth_client, user, address, card
    ):
        self.add_to_cart(user)

        response = self.checkout(
            auth_client, '10.00', card={**TEST_CARD, **card}
        )

        assert response.status_code == status.HTTP_201_CREATED

    def test_card_expiring_this_month_is_accepted(
        self, auth_client, user, address
    ):
        self.add_to_cart(user)

        with time_machine.travel('2030-06-15'):
            response = self.checkout(
                auth_client,
                '10.00',
                card={**TEST_CARD, 'exp_month': 6, 'exp_year': 2030},
            )

        assert response.status_code == status.HTTP_201_CREATED


class TestRejectedCheckout(CheckoutAPITest):
    def test_declined_card_creates_nothing(self, auth_client, user, address):
        item = self.add_to_cart(user, '10.00', stock=1)

        response = self.checkout(
            auth_client,
            '10.00',
            card={**TEST_CARD, 'number': '4000 0000 0000 0002'},
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'declined' in str(response.data['card'])
        assert not Order.objects.exists()
        item.product.refresh_from_db()
        assert item.product.quantity == 1
        assert CartItem.objects.filter(pk=item.pk).exists()

    def test_changed_price_returns_409_and_creates_nothing(
        self, auth_client, user, address
    ):
        self.add_to_cart(user, '10.00')

        response = self.checkout(auth_client, '9.00')

        assert response.status_code == status.HTTP_409_CONFLICT
        assert 'Prices changed' in str(response.data['detail'])
        assert not Order.objects.exists()

    def test_stock_taken_during_checkout_returns_409(
        self, auth_client, user, address, monkeypatch
    ):
        item = self.add_to_cart(user, '10.00', quantity=2, stock=2)
        real_lock = ProductQuerySet.lock_for_update

        def lock_after_someone_else_bought(queryset, product_ids):
            Product.objects.filter(pk=item.product_id).update(quantity=1)
            return real_lock(queryset, product_ids)

        monkeypatch.setattr(
            ProductQuerySet, 'lock_for_update', lock_after_someone_else_bought
        )

        response = self.checkout(auth_client, '20.00')

        assert response.status_code == status.HTTP_409_CONFLICT
        assert not Order.objects.exists()
        assert CartItem.objects.filter(pk=item.pk).exists()

    def test_duplicate_rows_cannot_exceed_stock(
        self, auth_client, user, address
    ):
        item = self.add_to_cart(user, '10.00', quantity=2, stock=3)
        CartItemFactory(user=user, product=item.product, quantity=2)

        response = self.checkout(auth_client, '40.00')

        assert response.status_code == status.HTTP_409_CONFLICT
        item.product.refresh_from_db()
        assert item.product.quantity == 3

    def test_empty_cart_returns_400(self, auth_client, address):
        response = self.checkout(auth_client, '0.00')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'nothing to check out' in str(response.data)

    def test_only_unavailable_items_returns_400(
        self, auth_client, user, address
    ):
        self.add_to_cart(user, '10.00', quantity=9, stock=1)

        response = self.checkout(auth_client, '0.00')

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_without_an_address_returns_400(self, auth_client, user):
        item = self.add_to_cart(user)

        response = self.checkout(auth_client, '10.00')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert response.data == {
            'non_field_errors': ['Add a shipping address before checking out.']
        }
        assert not Order.objects.exists()
        item.product.refresh_from_db()
        assert item.product.quantity == 5
        assert CartItem.objects.filter(pk=item.pk).exists()

    def test_another_users_address_is_never_used(self, auth_client, user):
        self.add_to_cart(user)
        AddressFactory()

        response = self.checkout(auth_client, '10.00')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert not Order.objects.exists()

    def test_card_method_requires_card(self, auth_client, user, address):
        self.add_to_cart(user)

        response = auth_client.post(
            CHECKOUT_URL,
            {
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
            ('number', '4242 4242 4242 4242 4242', 'valid card number'),
            ('number', '', 'may not be blank'),
            ('exp_month', 13, 'less than or equal to 12'),
            ('exp_month', 0, 'greater than or equal to 1'),
            ('exp_year', 2001, 'expired'),
            ('exp_year', 'soon', 'valid integer'),
            ('cvc', '12', '3 or 4 digit'),
            ('cvc', '12345', '3 or 4 digit'),
            ('cvc', 'abc', '3 or 4 digit'),
        ],
    )
    def test_rejects_malformed_card(
        self, auth_client, user, address, card_field, value, message
    ):
        self.add_to_cart(user)

        response = self.checkout(
            auth_client,
            '10.00',
            card={**TEST_CARD, card_field: value},
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert message in str(response.data['card'])
        assert not Payment.objects.exists()

    def test_requires_authentication(self, api_client):
        response = api_client.post(CHECKOUT_URL, {})

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_card_expired_last_month_is_rejected(
        self, auth_client, user, address
    ):
        self.add_to_cart(user)

        with time_machine.travel('2030-06-15'):
            response = self.checkout(
                auth_client,
                '10.00',
                card={**TEST_CARD, 'exp_month': 5, 'exp_year': 2030},
            )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'expired' in str(response.data['card'])
        assert not Order.objects.exists()

    def test_deleted_address_is_not_used(self, auth_client, user, address):
        self.add_to_cart(user)
        address.soft_delete()

        response = self.checkout(auth_client, '10.00')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'shipping address' in str(response.data['non_field_errors'])
        assert not Order.objects.exists()

    def test_empty_cart_is_reported_before_a_missing_address(
        self, auth_client
    ):
        response = self.checkout(auth_client, '0.00')

        assert response.data == {
            'non_field_errors': ['Your cart has nothing to check out.']
        }

    def test_ignores_an_address_field_in_the_request(
        self, auth_client, user, address
    ):
        self.add_to_cart(user)

        response = auth_client.post(
            CHECKOUT_URL,
            {
                'address': AddressFactory().pk,
                'payment_method': 'cod',
                'expected_total': '10.00',
            },
            format='json',
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['orders'][0]['shipping_address']['city'] == (
            'Lahore'
        )

    def test_requires_mandatory_fields(self, auth_client):
        response = auth_client.post(CHECKOUT_URL, {}, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'payment_method', 'expected_total'}

    @pytest.mark.parametrize(
        ('field', 'value'),
        [('payment_method', 'bitcoin'), ('expected_total', 'abc')],
    )
    def test_rejects_invalid_values(
        self, auth_client, user, address, field, value
    ):
        self.add_to_cart(user)
        payload = {
            'payment_method': 'cod',
            'expected_total': '10.00',
            field: value,
        }

        response = auth_client.post(CHECKOUT_URL, payload, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {field}
        assert not Order.objects.exists()
