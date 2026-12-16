import pytest
from django.urls import reverse
from rest_framework import status

from notifications.models import Notification
from orders.models import Order
from orders.tests.factories import OrderFactory, PaymentFactory
from reviews.models import Review
from reviews.serializers import MAX_COMMENT_LENGTH
from reviews.tests.factories import ReviewFactory
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

DELIVERED = Order.Status.DELIVERED
PAYLOAD = {'rating': 5, 'comment': 'Fast delivery, exactly as described.'}


class ReviewAPITest:
    def review_url(self, order):
        return reverse('order_review_create', args=[order.pk])

    def seller_reviews_url(self, seller):
        return reverse('seller_review_list', args=[seller.username])

    def post_review(self, client, order, **overrides):
        return client.post(
            self.review_url(order), {**PAYLOAD, **overrides}, format='json'
        )


class TestCreateReview(ReviewAPITest):
    def test_buyer_reviews_delivered_order(self, auth_client, user):
        order = OrderFactory(buyer=user, status=DELIVERED)

        response = self.post_review(auth_client, order)

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data['rating'] == 5
        assert response.data['buyer']['username'] == user.username
        review = Review.objects.get()
        assert (review.order, review.comment) == (order, PAYLOAD['comment'])

    def test_notifies_the_seller(self, auth_client, user):
        order = OrderFactory(buyer=user, status=DELIVERED)

        self.post_review(auth_client, order, rating=4)

        notification = Notification.objects.get()
        assert notification.recipient == order.seller
        assert notification.notification_type == Notification.Type.NEW_REVIEW
        assert notification.order == order
        assert notification.message == (
            f'{user.username} left you a 4-star review for order #{order.pk}.'
        )

    @pytest.mark.parametrize(
        'order_status',
        [
            Order.Status.PENDING,
            Order.Status.CONFIRMED,
            Order.Status.DISPATCHED,
            Order.Status.CANCELLED,
        ],
    )
    def test_rejects_orders_not_delivered(
        self, auth_client, user, order_status
    ):
        order = OrderFactory(buyer=user, status=order_status)

        response = self.post_review(auth_client, order)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'only review delivered orders' in str(response.data)
        assert not Review.objects.exists()

    def test_rejects_second_review(self, auth_client, user):
        order = OrderFactory(buyer=user, status=DELIVERED)
        ReviewFactory(order=order)

        response = self.post_review(auth_client, order)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'already reviewed' in str(response.data)
        assert Review.objects.count() == 1

    def test_seller_cannot_review_own_sale(self, auth_client, user):
        order = OrderFactory(seller=user, status=DELIVERED)

        response = self.post_review(auth_client, order)

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_stranger_gets_404(self, auth_client):
        order = OrderFactory(status=DELIVERED)

        response = self.post_review(auth_client, order)

        assert response.status_code == status.HTTP_404_NOT_FOUND

    @pytest.mark.parametrize(
        ('field', 'value'),
        [
            ('rating', 0),
            ('rating', 6),
            ('rating', 'great'),
            ('comment', ''),
            ('comment', 'x' * (MAX_COMMENT_LENGTH + 1)),
        ],
    )
    def test_rejects_invalid_input(self, auth_client, user, field, value):
        order = OrderFactory(buyer=user, status=DELIVERED)

        response = self.post_review(auth_client, order, **{field: value})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert field in response.data

    def test_requires_authentication(self, api_client):
        order = OrderFactory(status=DELIVERED)

        response = self.post_review(api_client, order)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_invalid_body_on_other_users_order_returns_404(self, auth_client):
        order = OrderFactory(status=DELIVERED)

        response = self.post_review(auth_client, order, rating=99)

        assert response.status_code == status.HTTP_404_NOT_FOUND

    @pytest.mark.parametrize('rating', [1, 5])
    def test_accepts_boundary_ratings(self, auth_client, user, rating):
        order = OrderFactory(buyer=user, status=DELIVERED)

        response = self.post_review(auth_client, order, rating=rating)

        assert response.status_code == status.HTTP_201_CREATED
        assert Review.objects.get().rating == rating

    def test_accepts_comment_of_maximum_length(self, auth_client, user):
        order = OrderFactory(buyer=user, status=DELIVERED)

        response = self.post_review(
            auth_client, order, comment='x' * MAX_COMMENT_LENGTH
        )

        assert response.status_code == status.HTTP_201_CREATED

    @pytest.mark.parametrize(
        ('field', 'value'),
        [('rating', -1), ('rating', None), ('comment', '   ')],
    )
    def test_rejects_more_invalid_input(self, auth_client, user, field, value):
        order = OrderFactory(buyer=user, status=DELIVERED)

        response = self.post_review(auth_client, order, **{field: value})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {field}
        assert not Review.objects.exists()

    def test_requires_rating_and_comment(self, auth_client, user):
        order = OrderFactory(buyer=user, status=DELIVERED)

        response = auth_client.post(self.review_url(order), {}, format='json')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'rating', 'comment'}

    def test_soft_deleted_order_returns_404(self, auth_client, user):
        order = OrderFactory(buyer=user, status=DELIVERED)
        order.soft_delete()

        response = self.post_review(auth_client, order)

        assert response.status_code == status.HTTP_404_NOT_FOUND
        assert not Review.objects.exists()

    def test_unknown_order_returns_404(self, auth_client):
        response = auth_client.post(
            reverse('order_review_create', args=[999999]),
            PAYLOAD,
            format='json',
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND


class TestSellerReviews(ReviewAPITest):
    def test_lists_sellers_reviews_newest_first(self, api_client):
        seller = UserFactory()
        older = ReviewFactory(order__seller=seller)
        newer = ReviewFactory(order__seller=seller)
        ReviewFactory()

        response = api_client.get(self.seller_reviews_url(seller))

        assert response.status_code == status.HTTP_200_OK
        assert [r['id'] for r in response.data['results']] == [
            newer.pk,
            older.pk,
        ]
        assert response.data['results'][0]['buyer']['username'] == (
            newer.order.buyer.username
        )

    def test_unknown_seller_returns_404(self, api_client):
        response = api_client.get(
            reverse('seller_review_list', args=['nobody'])
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_query_count_does_not_grow(
        self, api_client, django_assert_num_queries
    ):
        seller = UserFactory()
        ReviewFactory.create_batch(4, order__seller=seller)

        with django_assert_num_queries(3):
            api_client.get(self.seller_reviews_url(seller))

    def test_seller_without_reviews_has_empty_list(self, api_client, user):
        response = api_client.get(self.seller_reviews_url(user))

        assert response.status_code == status.HTTP_200_OK
        assert response.data['count'] == 0

    def test_deleted_seller_returns_404(self, api_client):
        seller = UserFactory()
        ReviewFactory(order__seller=seller)
        seller.soft_delete()

        response = api_client.get(self.seller_reviews_url(seller))

        assert response.status_code == status.HTTP_404_NOT_FOUND


class TestSellerRating(ReviewAPITest):
    def test_public_profile_shows_average_and_count(self, api_client):
        seller = UserFactory()
        for rating in (5, 4, 4):
            ReviewFactory(order__seller=seller, rating=rating)
        ReviewFactory(order__seller=seller, rating=1).soft_delete()

        response = api_client.get(
            reverse('public_profile', args=[seller.username])
        )

        assert response.data['rating'] == {'average': 4.3, 'count': 3}

    def test_seller_without_reviews_has_no_average(self, api_client, user):
        response = api_client.get(
            reverse('public_profile', args=[user.username])
        )

        assert response.data['rating'] == {'average': None, 'count': 0}

    def test_reviews_of_deleted_orders_do_not_count(self, api_client):
        seller = UserFactory()
        ReviewFactory(order__seller=seller, rating=5)
        hidden = ReviewFactory(order__seller=seller, rating=1)
        hidden.order.soft_delete()

        profile = api_client.get(
            reverse('public_profile', args=[seller.username])
        )
        reviews = api_client.get(self.seller_reviews_url(seller))

        assert profile.data['rating'] == {'average': 5.0, 'count': 1}
        assert hidden.pk not in [r['id'] for r in reviews.data['results']]
        assert reviews.data['count'] == 1

    @pytest.mark.parametrize(
        ('ratings', 'average'),
        [((5,), 5.0), ((1, 2), 1.5), ((4, 4, 5), 4.3), ((1, 1, 2), 1.3)],
    )
    def test_average_is_rounded_to_one_decimal(
        self, api_client, ratings, average
    ):
        seller = UserFactory()
        for rating in ratings:
            ReviewFactory(order__seller=seller, rating=rating)

        response = api_client.get(
            reverse('public_profile', args=[seller.username])
        )

        assert response.data['rating'] == {
            'average': average,
            'count': len(ratings),
        }


class TestOrderDetailReview(ReviewAPITest):
    def test_shows_review_once_left(self, auth_client, user):
        order = OrderFactory(buyer=user, status=DELIVERED)
        PaymentFactory(order=order)
        review = ReviewFactory(order=order, rating=3)

        response = auth_client.get(reverse('order_detail', args=[order.pk]))

        assert response.data['review']['id'] == review.pk
        assert response.data['review']['rating'] == 3

    def test_review_is_null_before_reviewing(self, auth_client, user):
        order = OrderFactory(buyer=user, status=DELIVERED)
        PaymentFactory(order=order)

        response = auth_client.get(reverse('order_detail', args=[order.pk]))

        assert response.data['review'] is None


class TestReviewStr(ReviewAPITest):
    def test_shows_rating_and_order(self):
        review = ReviewFactory(rating=4)

        assert str(review) == f'4-star review of order {review.order_id}'
