from django.utils import timezone

from core.managers import SoftDeleteManager


class PaymentManager(SoftDeleteManager):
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
