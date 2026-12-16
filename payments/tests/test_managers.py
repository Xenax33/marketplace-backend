from decimal import Decimal

import pytest

from orders.tests.factories import OrderFactory
from payments.models import Payment

pytestmark = pytest.mark.django_db


class TestPaymentRecord:
    def test_card_payment_is_paid_with_last4_only(self):
        order = OrderFactory(total_amount=Decimal('25.50'))

        payment = Payment.objects.record(
            order, Payment.Method.CARD, 'mock_abc', '4242424242424242'
        )

        assert payment.status == Payment.Status.PAID
        assert payment.amount == Decimal('25.50')
        assert payment.card_last4 == '4242'
        assert payment.transaction_id == 'mock_abc'
        assert payment.paid_at is not None

    def test_cash_on_delivery_is_pending(self):
        order = OrderFactory()

        payment = Payment.objects.record(order, Payment.Method.COD)

        assert payment.status == Payment.Status.PENDING
        assert payment.card_last4 == ''
        assert payment.transaction_id == ''
        assert payment.paid_at is None

    def test_cash_on_delivery_never_keeps_card_digits(self):
        order = OrderFactory()

        payment = Payment.objects.record(
            order, Payment.Method.COD, card_number='4000000000000002'
        )

        assert payment.card_last4 == ''
