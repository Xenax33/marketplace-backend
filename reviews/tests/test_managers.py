import pytest
from django.core.exceptions import ValidationError

from notifications.models import Notification
from orders.models import Order
from orders.tests.factories import OrderFactory
from reviews.models import Review
from reviews.tests.factories import ReviewFactory

pytestmark = pytest.mark.django_db


class TestReviewCreateForOrder:
    def test_reviews_a_delivered_order_and_notifies_the_seller(self):
        order = OrderFactory(status=Order.Status.DELIVERED)

        review = Review.objects.create_for_order(order, 4, 'Fast shipping.')

        assert (review.order, review.rating, review.comment) == (
            order,
            4,
            'Fast shipping.',
        )
        notification = Notification.objects.get()
        assert notification.recipient_id == order.seller_id
        assert notification.notification_type == Notification.Type.NEW_REVIEW

    @pytest.mark.parametrize(
        'status',
        [
            Order.Status.PENDING,
            Order.Status.CONFIRMED,
            Order.Status.DISPATCHED,
            Order.Status.CANCELLED,
        ],
    )
    def test_rejects_orders_that_are_not_delivered(self, status):
        order = OrderFactory(status=status)

        with pytest.raises(ValidationError, match='only review delivered'):
            Review.objects.create_for_order(order, 5, 'Too early.')

        assert not Review.objects.exists()
        assert not Notification.objects.exists()

    def test_rejects_a_second_review(self):
        existing = ReviewFactory()

        with pytest.raises(ValidationError, match='already reviewed'):
            Review.objects.create_for_order(existing.order, 1, 'Again.')

        assert Review.objects.count() == 1

    def test_a_soft_deleted_review_does_not_block_a_new_one(self):
        existing = ReviewFactory()
        existing.soft_delete()

        Review.objects.create_for_order(existing.order, 3, 'Second try.')

        assert existing.order.reviews.count() == 1
