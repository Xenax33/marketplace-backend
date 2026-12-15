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


class TestSettleCancellation:
    def test_refunds_paid_and_cancels_pending(self):
        order = OrderFactory()
        paid = Payment.objects.record(
            order, Payment.Method.CARD, 'mock_1', '4242424242424242'
        )
        pending = Payment.objects.record(order, Payment.Method.COD)

        order.payments.settle_cancellation()

        paid.refresh_from_db()
        pending.refresh_from_db()
        assert paid.status == Payment.Status.REFUNDED
        assert pending.status == Payment.Status.CANCELLED

    def test_leaves_other_orders_alone(self):
        order = OrderFactory()
        other = Payment.objects.record(OrderFactory(), Payment.Method.COD)

        order.payments.settle_cancellation()

        other.refresh_from_db()
        assert other.status == Payment.Status.PENDING


class TestCollectCashOnDelivery:
    def test_marks_pending_cash_payment_paid(self):
        order = OrderFactory()
        payment = Payment.objects.record(order, Payment.Method.COD)

        order.payments.collect_cash_on_delivery()

        payment.refresh_from_db()
        assert payment.status == Payment.Status.PAID
        assert payment.paid_at is not None

    def test_leaves_card_payments_unchanged(self):
        order = OrderFactory()
        payment = Payment.objects.record(
            order, Payment.Method.CARD, 'mock_1', '4242424242424242'
        )
        paid_at = payment.paid_at

        order.payments.collect_cash_on_delivery()

        payment.refresh_from_db()
        assert payment.status == Payment.Status.PAID
        assert payment.paid_at == paid_at
