import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework import status

from notifications.models import Notification
from notifications.tests.factories import NotificationFactory
from products.tests.factories import ProductFactory

pytestmark = pytest.mark.django_db

LIST_URL = reverse('notification_list')
UNREAD_COUNT_URL = reverse('notification_unread_count')
MARK_ALL_READ_URL = reverse('notification_mark_all_read')


class NotificationAPITest:
    def detail_url(self, notification):
        return reverse('notification_detail', args=[notification.pk])

    def result_ids(self, response):
        return [item['id'] for item in response.data['results']]


class TestNotificationList(NotificationAPITest):
    def test_lists_only_mine_newest_first(self, auth_client, user):
        older = NotificationFactory(recipient=user)
        newer = NotificationFactory(recipient=user)
        NotificationFactory()

        response = auth_client.get(LIST_URL)

        assert response.status_code == status.HTTP_200_OK
        assert self.result_ids(response) == [newer.pk, older.pk]
        assert response.data['results'][0]['is_read'] is False

    def test_links_the_product_of_wishlist_notifications(
        self, auth_client, user
    ):
        product = ProductFactory()
        NotificationFactory(
            recipient=user,
            notification_type=Notification.Type.WISHLIST_PRICE_DROP,
            product=product,
        )
        NotificationFactory(recipient=user)

        response = auth_client.get(LIST_URL)

        products = [item['product'] for item in response.data['results']]
        assert products == [None, product.pk]

    def test_filters_by_read_state(self, auth_client, user):
        unread = NotificationFactory(recipient=user)
        read = NotificationFactory(recipient=user, read_at=timezone.now())

        unread_response = auth_client.get(LIST_URL, {'is_read': 'false'})
        read_response = auth_client.get(LIST_URL, {'is_read': 'true'})

        assert self.result_ids(unread_response) == [unread.pk]
        assert self.result_ids(read_response) == [read.pk]

    def test_query_count_does_not_grow(
        self, auth_client, user, django_assert_num_queries
    ):
        NotificationFactory.create_batch(5, recipient=user)

        with django_assert_num_queries(2):
            auth_client.get(LIST_URL)

    def test_requires_authentication(self, api_client):
        response = api_client.get(LIST_URL)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_invalid_read_filter_returns_400(self, auth_client):
        response = auth_client.get(LIST_URL, {'is_read': 'maybe'})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'is_read'}

    def test_hides_soft_deleted_notifications(self, auth_client, user):
        kept = NotificationFactory(recipient=user)
        NotificationFactory(recipient=user).soft_delete()

        response = auth_client.get(LIST_URL)

        assert self.result_ids(response) == [kept.pk]

    def test_empty_list_when_no_notifications(self, auth_client):
        response = auth_client.get(LIST_URL)

        assert response.data['count'] == 0


class TestUnreadCount(NotificationAPITest):
    def test_counts_only_my_unread(self, auth_client, user):
        NotificationFactory.create_batch(2, recipient=user)
        NotificationFactory(recipient=user, read_at=timezone.now())
        NotificationFactory()

        response = auth_client.get(UNREAD_COUNT_URL)

        assert response.data == {'unread_count': 2}

    def test_uses_one_query(self, auth_client, django_assert_num_queries):
        with django_assert_num_queries(1):
            auth_client.get(UNREAD_COUNT_URL)

    def test_is_zero_when_everything_is_read(self, auth_client, user):
        NotificationFactory(recipient=user, read_at=timezone.now())

        response = auth_client.get(UNREAD_COUNT_URL)

        assert response.data == {'unread_count': 0}

    def test_ignores_soft_deleted_notifications(self, auth_client, user):
        NotificationFactory(recipient=user).soft_delete()

        response = auth_client.get(UNREAD_COUNT_URL)

        assert response.data == {'unread_count': 0}

    def test_requires_authentication(self, api_client):
        response = api_client.get(UNREAD_COUNT_URL)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


class TestMarkRead(NotificationAPITest):
    def test_marks_one_read_and_unread(self, auth_client, user):
        notification = NotificationFactory(recipient=user)

        read = auth_client.patch(
            self.detail_url(notification), {'is_read': True}, format='json'
        )
        notification.refresh_from_db()
        read_at = notification.read_at
        unread = auth_client.patch(
            self.detail_url(notification), {'is_read': False}, format='json'
        )

        assert read.data['is_read'] is True
        assert read_at is not None
        assert unread.data['is_read'] is False
        notification.refresh_from_db()
        assert notification.read_at is None

    def test_requires_is_read(self, auth_client, user):
        notification = NotificationFactory(recipient=user)

        response = auth_client.patch(
            self.detail_url(notification), {}, format='json'
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'required' in str(response.data['is_read'])

    def test_ignores_message_changes(self, auth_client, user):
        notification = NotificationFactory(recipient=user, message='Original')

        auth_client.patch(
            self.detail_url(notification),
            {'is_read': True, 'message': 'Edited'},
            format='json',
        )

        notification.refresh_from_db()
        assert notification.message == 'Original'

    def test_other_users_notification_returns_404(self, auth_client):
        notification = NotificationFactory()

        response = auth_client.patch(
            self.detail_url(notification), {'is_read': True}, format='json'
        )

        assert response.status_code == status.HTTP_404_NOT_FOUND
        notification.refresh_from_db()
        assert notification.read_at is None

    def test_mark_all_read_only_touches_mine(self, auth_client, user):
        NotificationFactory.create_batch(3, recipient=user)
        NotificationFactory(recipient=user, read_at=timezone.now())
        other = NotificationFactory()

        response = auth_client.post(MARK_ALL_READ_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data == {'marked_read': 3}
        assert not Notification.objects.filter(
            recipient=user, read_at__isnull=True
        ).exists()
        other.refresh_from_db()
        assert other.read_at is None

    @pytest.mark.parametrize('value', ['maybe', None, ''])
    def test_rejects_invalid_is_read(self, auth_client, user, value):
        notification = NotificationFactory(recipient=user)

        response = auth_client.patch(
            self.detail_url(notification), {'is_read': value}, format='json'
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        notification.refresh_from_db()
        assert notification.read_at is None

    def test_marking_read_twice_keeps_first_read_time(self, auth_client, user):
        notification = NotificationFactory(recipient=user)
        auth_client.patch(
            self.detail_url(notification), {'is_read': True}, format='json'
        )
        notification.refresh_from_db()
        first_read_at = notification.read_at

        auth_client.patch(
            self.detail_url(notification), {'is_read': True}, format='json'
        )

        notification.refresh_from_db()
        assert notification.read_at == first_read_at

    def test_put_is_not_allowed(self, auth_client, user):
        notification = NotificationFactory(recipient=user)

        response = auth_client.put(
            self.detail_url(notification), {'is_read': True}, format='json'
        )

        assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

    def test_mark_all_read_with_nothing_unread_returns_zero(
        self, auth_client, user
    ):
        NotificationFactory(recipient=user, read_at=timezone.now())

        response = auth_client.post(MARK_ALL_READ_URL)

        assert response.data == {'marked_read': 0}

    def test_mark_all_read_requires_authentication(self, api_client):
        notification = NotificationFactory()

        response = api_client.post(MARK_ALL_READ_URL)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
        notification.refresh_from_db()
        assert notification.read_at is None


class TestNotificationStr(NotificationAPITest):
    def test_str(self):
        notification = NotificationFactory()

        assert str(notification) == (
            f'New order for {notification.recipient_id}'
        )
