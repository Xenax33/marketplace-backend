import pytest
from django.db import connection
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from orders.tests.factories import PaymentFactory

pytestmark = pytest.mark.django_db

PAYMENT_CHANGELIST = reverse('admin:payments_payment_changelist')


def count_queries(client, url):
    with CaptureQueriesContext(connection) as context:
        client.get(url)
    return len(context.captured_queries)


class TestPaymentAdmin:
    def test_columns_include_the_order_with_id_first(self, admin_client):
        payment = PaymentFactory()

        response = admin_client.get(PAYMENT_CHANGELIST)

        assert response.context['cl'].list_display == [
            'action_checkbox',
            'id',
            'order',
            'method',
            'status',
            'amount',
            'card_last4',
            'paid_at',
            'is_deleted',
        ]
        content = response.content.decode()
        assert f'Order #{payment.order_id}' in content
        assert (
            reverse('admin:payments_payment_change', args=[payment.pk])
            in content
        )

    def test_changelist_has_no_n_plus_one(self, admin_client):
        PaymentFactory()
        queries_with_one = count_queries(admin_client, PAYMENT_CHANGELIST)

        PaymentFactory.create_batch(5)

        assert count_queries(admin_client, PAYMENT_CHANGELIST) == (
            queries_with_one
        )
