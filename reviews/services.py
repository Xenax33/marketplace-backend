from django.db import transaction
from rest_framework.exceptions import ValidationError

from notifications.models import Notification
from orders.models import Order
from reviews.models import Review


def create_review(order, rating, comment):
    with transaction.atomic():
        order = (
            Order.objects.select_for_update(of=('self',))
            .select_related('buyer')
            .get(pk=order.pk)
        )
        if order.status != Order.Status.DELIVERED:
            raise ValidationError(
                {'non_field_errors': ['You can only review delivered orders.']}
            )
        if order.reviews.exists():
            raise ValidationError(
                {'non_field_errors': ['You have already reviewed this order.']}
            )
        review = Review.objects.create(
            order=order, rating=rating, comment=comment
        )
        Notification.objects.notify_new_review(order, review)
    return review
