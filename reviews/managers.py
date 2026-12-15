from django.core.exceptions import ValidationError
from django.db import transaction

from core.managers import SoftDeleteManager
from notifications.models import Notification


class ReviewManager(SoftDeleteManager):
    def create_for_order(self, order, rating, comment):
        order_model = self.model._meta.get_field('order').related_model
        with transaction.atomic():
            order = (
                order_model.objects.select_for_update(of=('self',))
                .select_related('buyer')
                .get(pk=order.pk)
            )
            if order.status != order_model.Status.DELIVERED:
                raise ValidationError('You can only review delivered orders.')
            if order.reviews.exists():
                raise ValidationError('You have already reviewed this order.')
            review = self.create(order=order, rating=rating, comment=comment)
            Notification.objects.notify_new_review(order, review)
        return review
