import pytest
import time_machine
from django.urls import reverse
from rest_framework import status

from orders.tests.factories import (
    OrderFactory,
    OrderItemFactory,
    OrderStatusHistoryFactory,
    PaymentFactory,
)

pytestmark = pytest.mark.django_db

ORDER_LIST_URL = reverse('order_list')
SALE_LIST_URL = reverse('sale_list')


class OrderAPITest:
    def full_order(self, **kwargs):
        order = OrderFactory(**kwargs)
        OrderItemFactory.create_batch(2, order=order)
        PaymentFactory(order=order)
        OrderStatusHistoryFactory(order=order)
        return order

    def result_ids(self, response):
        return [order['id'] for order in response.data['results']]


class TestBuyerOrders(OrderAPITest):
    def test_lists_only_my_purchases_newest_first(self, auth_client, user):
        older = self.full_order(buyer=user)
        newer = self.full_order(buyer=user)
        self.full_order(seller=user)
        self.full_order()

        response = auth_client.get(ORDER_LIST_URL)

        assert response.status_code == status.HTTP_200_OK
        assert self.result_ids(response) == [newer.pk, older.pk]
        assert len(response.data['results'][0]['items']) == 2

    def test_detail_includes_shipping_payment_and_history(
        self, auth_client, user
    ):
        order = self.full_order(buyer=user)

        response = auth_client.get(reverse('order_detail', args=[order.pk]))

        assert response.status_code == status.HTTP_200_OK
        assert response.data['shipping_address']['country'] == 'PK'
        assert response.data['payment']['method'] == 'cod'
        assert len(response.data['status_history']) == 1

    def test_cannot_see_other_peoples_orders(self, auth_client, user):
        sold_by_me = self.full_order(seller=user)
        stranger_order = self.full_order()

        responses = [
            auth_client.get(reverse('order_detail', args=[sold_by_me.pk])),
            auth_client.get(reverse('order_detail', args=[stranger_order.pk])),
        ]

        assert all(
            response.status_code == status.HTTP_404_NOT_FOUND
            for response in responses
        )

    def test_list_query_count_does_not_grow(
        self, auth_client, user, django_assert_num_queries
    ):
        for _ in range(4):
            self.full_order(buyer=user)

        with django_assert_num_queries(3):
            auth_client.get(ORDER_LIST_URL)

    def test_detail_query_count(
        self, auth_client, user, django_assert_num_queries
    ):
        order = self.full_order(buyer=user)

        with django_assert_num_queries(4):
            auth_client.get(reverse('order_detail', args=[order.pk]))

    def test_requires_authentication(self, api_client):
        response = api_client.get(ORDER_LIST_URL)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_detail_lists_status_history_oldest_first(self, auth_client, user):
        order = OrderFactory(buyer=user)
        PaymentFactory(order=order)
        with time_machine.travel('2030-01-01 10:00'):
            OrderStatusHistoryFactory(
                order=order, from_status='', to_status='pending'
            )
        with time_machine.travel('2030-01-02 10:00'):
            OrderStatusHistoryFactory(
                order=order, from_status='pending', to_status='confirmed'
            )

        response = auth_client.get(reverse('order_detail', args=[order.pk]))

        assert [
            entry['to_status'] for entry in response.data['status_history']
        ] == ['pending', 'confirmed']

    def test_unknown_order_returns_404(self, auth_client):
        response = auth_client.get(reverse('order_detail', args=[999999]))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_soft_deleted_order_returns_404(self, auth_client, user):
        order = self.full_order(buyer=user)
        order.soft_delete()

        response = auth_client.get(reverse('order_detail', args=[order.pk]))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_empty_list_when_no_purchases(self, auth_client):
        response = auth_client.get(ORDER_LIST_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] == 0


class TestSellerSales(OrderAPITest):
    def test_lists_only_my_sales(self, auth_client, user):
        sale = self.full_order(seller=user)
        self.full_order(buyer=user)

        response = auth_client.get(SALE_LIST_URL)

        assert self.result_ids(response) == [sale.pk]

    def test_detail_shows_buyer_and_shipping(self, auth_client, user):
        sale = self.full_order(seller=user)

        response = auth_client.get(reverse('sale_detail', args=[sale.pk]))

        assert response.status_code == status.HTTP_200_OK
        assert response.data['buyer']['username'] == sale.buyer.username
        assert response.data['shipping_address']['full_name'] == (
            sale.shipping_full_name
        )

    def test_cannot_see_own_purchase_as_a_sale(self, auth_client, user):
        purchase = self.full_order(buyer=user)

        response = auth_client.get(reverse('sale_detail', args=[purchase.pk]))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_list_query_count_does_not_grow(
        self, auth_client, user, django_assert_num_queries
    ):
        for _ in range(4):
            self.full_order(seller=user)

        with django_assert_num_queries(3):
            auth_client.get(SALE_LIST_URL)

    def test_cannot_see_other_sellers_sales(self, auth_client):
        sale = self.full_order()

        response = auth_client.get(reverse('sale_detail', args=[sale.pk]))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_requires_authentication(self, api_client):
        response = api_client.get(SALE_LIST_URL)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
