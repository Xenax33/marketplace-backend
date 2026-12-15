import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from orders.tests.factories import OrderFactory, OrderItemFactory

pytestmark = pytest.mark.django_db

ORDER_CHANGELIST = reverse('admin:orders_order_changelist')
ORDER_ITEM_CHANGELIST = reverse('admin:orders_orderitem_changelist')


def count_queries(client, url):
    with CaptureQueriesContext(connection) as context:
        client.get(url)
    return len(context.captured_queries)


class TestOrderAdmin:
    def test_columns_are_real_fields_with_id_first(self, admin_client):
        order = OrderFactory()

        response = admin_client.get(ORDER_CHANGELIST)

        assert response.context['cl'].list_display == [
            'action_checkbox',
            'id',
            'buyer',
            'seller',
            'status',
            'total_amount',
            'created_at',
            'is_deleted',
        ]
        assert (
            reverse('admin:orders_order_change', args=[order.pk])
            in response.content.decode()
        )

    def test_changelist_has_no_n_plus_one(self, admin_client):
        OrderFactory()
        queries_with_one = count_queries(admin_client, ORDER_CHANGELIST)

        OrderFactory.create_batch(5)

        assert count_queries(admin_client, ORDER_CHANGELIST) == (
            queries_with_one
        )


class TestOrderItemAdmin:
    def test_columns_show_the_title_instead_of_str(self, admin_client):
        item = OrderItemFactory(product_title='Vintage camera')

        response = admin_client.get(ORDER_ITEM_CHANGELIST)

        assert response.context['cl'].list_display == [
            'action_checkbox',
            'id',
            'order',
            'product_title',
            'unit_price',
            'quantity',
        ]
        content = response.content.decode()
        assert 'Vintage camera' in content
        assert (
            reverse('admin:orders_orderitem_change', args=[item.pk]) in content
        )

    def test_changelist_has_no_n_plus_one(self, admin_client):
        OrderItemFactory()
        queries_with_one = count_queries(admin_client, ORDER_ITEM_CHANGELIST)

        OrderItemFactory.create_batch(5)

        assert count_queries(admin_client, ORDER_ITEM_CHANGELIST) == (
            queries_with_one
        )
