import pytest
from django.urls import reverse
from rest_framework import status

from orders.models import Order, OrderStatusHistory
from orders.tests.factories import (
    OrderFactory,
    OrderItemFactory,
    PaymentFactory,
)
from payments.models import Payment
from products.models import Product
from products.tests.factories import ProductFactory

pytestmark = pytest.mark.django_db

PENDING = Order.Status.PENDING
CONFIRMED = Order.Status.CONFIRMED
DISPATCHED = Order.Status.DISPATCHED
DELIVERED = Order.Status.DELIVERED
CANCELLED = Order.Status.CANCELLED


class OrderStatusAPITest:
    def sale_url(self, order):
        return reverse('sale_detail', args=[order.pk])

    def order_url(self, order):
        return reverse('order_detail', args=[order.pk])

    def make_order(
        self,
        order_status=PENDING,
        method=Payment.Method.COD,
        payment_status=Payment.Status.PENDING,
        **kwargs,
    ):
        order = OrderFactory(status=order_status, **kwargs)
        PaymentFactory(order=order, method=method, status=payment_status)
        return order

    def set_status(self, client, url, new_status):
        return client.patch(url, {'status': new_status}, format='json')


class TestSellerTransitions(OrderStatusAPITest):
    def test_full_happy_path_records_history(self, auth_client, user):
        order = self.make_order(seller=user)

        for new_status in (CONFIRMED, DISPATCHED, DELIVERED):
            response = self.set_status(
                auth_client, self.sale_url(order), new_status
            )
            assert response.status_code == status.HTTP_200_OK
            assert response.data['status'] == new_status

        history = [
            (entry['from_status'], entry['to_status'], entry['changed_by'])
            for entry in response.data['status_history']
        ]
        assert history == [
            (PENDING, CONFIRMED, user.username),
            (CONFIRMED, DISPATCHED, user.username),
            (DISPATCHED, DELIVERED, user.username),
        ]

    @pytest.mark.parametrize(
        ('current', 'requested'),
        [
            (PENDING, DISPATCHED),
            (PENDING, DELIVERED),
            (CONFIRMED, PENDING),
            (DISPATCHED, CANCELLED),
            (DELIVERED, CANCELLED),
            (CANCELLED, CONFIRMED),
            (PENDING, PENDING),
        ],
    )
    def test_rejects_disallowed_transitions(
        self, auth_client, user, current, requested
    ):
        order = self.make_order(order_status=current, seller=user)

        response = self.set_status(
            auth_client, self.sale_url(order), requested
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert f"Can't change a {current} order to {requested}" in str(
            response.data['status']
        )
        order.refresh_from_db()
        assert order.status == current
        assert not OrderStatusHistory.objects.filter(order=order).exists()

    @pytest.mark.parametrize('current', [PENDING, CONFIRMED])
    def test_can_cancel_before_dispatch(self, auth_client, user, current):
        order = self.make_order(order_status=current, seller=user)

        response = self.set_status(
            auth_client, self.sale_url(order), CANCELLED
        )

        assert response.status_code == status.HTTP_200_OK

    def test_requires_status(self, auth_client, user):
        order = self.make_order(seller=user)

        response = auth_client.patch(self.sale_url(order), {}, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'required' in str(response.data['status'])

    def test_ignores_other_fields(self, auth_client, user):
        order = self.make_order(seller=user)

        auth_client.patch(
            self.sale_url(order),
            {'status': CONFIRMED, 'total_amount': '0.01'},
            format='json',
        )

        order.refresh_from_db()
        assert order.total_amount != 0

    @pytest.mark.parametrize('value', ['shipped', '', None, 5])
    def test_rejects_invalid_status_values(self, auth_client, user, value):
        order = self.make_order(seller=user)

        response = self.set_status(auth_client, self.sale_url(order), value)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'status'}
        order.refresh_from_db()
        assert order.status == PENDING

    def test_requires_authentication(self, api_client):
        order = self.make_order()

        response = self.set_status(api_client, self.sale_url(order), CONFIRMED)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        order.refresh_from_db()
        assert order.status == PENDING

    def test_put_is_not_allowed(self, auth_client, user):
        order = self.make_order(seller=user)

        response = auth_client.put(self.sale_url(order), {'status': CONFIRMED})

        assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

    def test_cannot_change_other_sellers_order(self, auth_client):
        order = self.make_order()

        response = self.set_status(
            auth_client, self.sale_url(order), CONFIRMED
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        order.refresh_from_db()
        assert order.status == PENDING


class TestBuyerCancel(OrderStatusAPITest):
    def test_buyer_can_cancel_pending_order(self, auth_client, user):
        order = self.make_order(buyer=user)

        response = self.set_status(
            auth_client, self.order_url(order), CANCELLED
        )

        assert response.status_code == status.HTTP_200_OK
        assert response.data['status_history'][-1]['changed_by'] == (
            user.username
        )

    def test_buyer_cannot_cancel_confirmed_order(self, auth_client, user):
        order = self.make_order(order_status=CONFIRMED, buyer=user)

        response = self.set_status(
            auth_client, self.order_url(order), CANCELLED
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.parametrize('requested', [CONFIRMED, DELIVERED])
    def test_buyer_cannot_make_seller_transitions(
        self, auth_client, user, requested
    ):
        order = self.make_order(buyer=user)

        response = self.set_status(
            auth_client, self.order_url(order), requested
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    @pytest.mark.parametrize('current', [CANCELLED, DELIVERED, DISPATCHED])
    def test_buyer_cannot_cancel_after_pending(
        self, auth_client, user, current
    ):
        order = self.make_order(order_status=current, buyer=user)

        response = self.set_status(
            auth_client, self.order_url(order), CANCELLED
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        order.refresh_from_db()
        assert order.status == current

    def test_cannot_cancel_other_buyers_order(self, auth_client):
        order = self.make_order()

        response = self.set_status(
            auth_client, self.order_url(order), CANCELLED
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        order.refresh_from_db()
        assert order.status == PENDING

    def test_records_buyer_as_the_one_who_cancelled(self, auth_client, user):
        order = self.make_order(buyer=user)

        self.set_status(auth_client, self.order_url(order), CANCELLED)

        history = OrderStatusHistory.objects.get(order=order)
        assert (history.from_status, history.to_status) == (PENDING, CANCELLED)
        assert history.changed_by == user
        assert history.changed_by != order.seller

    def test_seller_cannot_use_buyer_endpoint(self, auth_client, user):
        order = self.make_order(seller=user)

        response = self.set_status(
            auth_client, self.order_url(order), CANCELLED
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND


class TestCancellationEffects(OrderStatusAPITest):
    def test_restores_stock_and_reactivates_sold_out_product(
        self, auth_client, user
    ):
        order = self.make_order(seller=user)
        product = ProductFactory(seller=user, quantity=0)
        OrderItemFactory(order=order, product=product, quantity=3)

        self.set_status(auth_client, self.sale_url(order), CANCELLED)

        product.refresh_from_db()
        assert product.quantity == 3
        assert product.status == Product.Status.ACTIVE

    def test_restocks_hidden_and_deleted_products_without_showing_them(
        self, auth_client, user
    ):
        order = self.make_order(seller=user)
        hidden = ProductFactory(
            seller=user, quantity=1, status=Product.Status.HIDDEN
        )
        deleted = ProductFactory(seller=user, quantity=1)
        OrderItemFactory(order=order, product=hidden, quantity=2)
        OrderItemFactory(order=order, product=deleted, quantity=2)
        deleted.delete()

        self.set_status(auth_client, self.sale_url(order), CANCELLED)

        hidden.refresh_from_db()
        deleted.refresh_from_db()
        assert (hidden.quantity, hidden.status) == (3, Product.Status.HIDDEN)
        assert (deleted.quantity, deleted.is_deleted) == (3, True)

    def test_restores_stock_only_once(self, auth_client, user):
        order = self.make_order(seller=user)
        product = ProductFactory(seller=user, quantity=1)
        OrderItemFactory(order=order, product=product, quantity=2)

        first = self.set_status(auth_client, self.sale_url(order), CANCELLED)
        second = self.set_status(auth_client, self.sale_url(order), CANCELLED)

        assert first.status_code == status.HTTP_200_OK
        assert second.status_code == status.HTTP_400_BAD_REQUEST
        product.refresh_from_db()
        assert product.quantity == 3

    def test_restores_stock_of_every_item(self, auth_client, user):
        order = self.make_order(seller=user)
        products = ProductFactory.create_batch(2, seller=user, quantity=0)
        for product in products:
            OrderItemFactory(order=order, product=product, quantity=2)

        self.set_status(auth_client, self.sale_url(order), CANCELLED)

        for product in products:
            product.refresh_from_db()
            assert product.quantity == 2

    def test_refunds_paid_card_payment(self, auth_client, user):
        order = self.make_order(
            seller=user,
            method=Payment.Method.CARD,
            payment_status=Payment.Status.PAID,
        )

        response = self.set_status(
            auth_client, self.sale_url(order), CANCELLED
        )

        assert response.data['payment']['status'] == Payment.Status.REFUNDED

    def test_cancels_pending_cash_on_delivery_payment(self, auth_client, user):
        order = self.make_order(seller=user)

        response = self.set_status(
            auth_client, self.sale_url(order), CANCELLED
        )

        assert response.data['payment']['status'] == Payment.Status.CANCELLED


class TestDeliveryEffects(OrderStatusAPITest):
    def test_marks_cash_on_delivery_as_paid(self, auth_client, user):
        order = self.make_order(order_status=DISPATCHED, seller=user)

        response = self.set_status(
            auth_client, self.sale_url(order), DELIVERED
        )

        payment = response.data['payment']
        assert payment['status'] == Payment.Status.PAID
        assert payment['paid_at'] is not None

    def test_leaves_card_payment_unchanged(self, auth_client, user):
        order = self.make_order(
            order_status=DISPATCHED,
            seller=user,
            method=Payment.Method.CARD,
            payment_status=Payment.Status.PAID,
        )

        response = self.set_status(
            auth_client, self.sale_url(order), DELIVERED
        )

        assert response.data['payment']['status'] == Payment.Status.PAID
        assert response.data['payment']['paid_at'] is None
