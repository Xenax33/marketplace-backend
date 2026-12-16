from django.utils import timezone

from core.managers import SoftDeleteManager, SoftDeleteQuerySet


class PaymentQuerySet(SoftDeleteQuerySet):
    def settle_cancellation(self):
        now = timezone.now()
        self.filter(status=self.model.Status.PAID).update(
            status=self.model.Status.REFUNDED, updated_at=now
        )
        self.filter(status=self.model.Status.PENDING).update(
            status=self.model.Status.CANCELLED, updated_at=now
        )

    def collect_cash_on_delivery(self):
        now = timezone.now()
        self.filter(
            method=self.model.Method.COD, status=self.model.Status.PENDING
        ).update(status=self.model.Status.PAID, paid_at=now, updated_at=now)


class PaymentManager(SoftDeleteManager.from_queryset(PaymentQuerySet)):
    def record(self, order, method, transaction_id='', card_number=''):
        is_card = method == self.model.Method.CARD
        return self.create(
            order=order,
            method=method,
            status=(
                self.model.Status.PAID
                if is_card
                else self.model.Status.PENDING
            ),
            amount=order.total_amount,
            card_last4=card_number[-4:] if is_card else '',
            transaction_id=transaction_id,
            paid_at=timezone.now() if is_card else None,
        )
