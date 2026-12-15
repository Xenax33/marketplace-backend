from datetime import timedelta

import pytest
import time_machine
from django.utils import timezone

from notifications.models import Notification
from notifications.tests.factories import NotificationFactory
from orders.tests.factories import OrderFactory

pytestmark = pytest.mark.django_db


class TestNotifyNewOrder:
    def test_tells_the_seller_with_buyer_and_total(self):
        order = OrderFactory()

        notification = Notification.objects.notify_new_order(order)

        assert notification.recipient_id == order.seller_id
        assert notification.notification_type == Notification.Type.NEW_ORDER
        assert notification.order == order
        assert notification.message == (
            f'New order #{order.pk} from {order.buyer.username}: '
            f'${order.total_amount}.'
        )


class TestNotifyStatusChanged:
    def test_seller_change_goes_to_the_buyer(self):
        order = OrderFactory(status='confirmed')

        notification = Notification.objects.notify_status_changed(
            order, order.seller
        )

        assert notification.recipient_id == order.buyer_id
        assert notification.notification_type == (
            Notification.Type.ORDER_STATUS_CHANGED
        )
        assert notification.message == f'Your order #{order.pk} was confirmed.'

    def test_buyer_cancel_goes_to_the_seller(self):
        order = OrderFactory(status='cancelled')

        notification = Notification.objects.notify_status_changed(
            order, order.buyer
        )

        assert notification.recipient_id == order.seller_id
        assert notification.notification_type == (
            Notification.Type.ORDER_CANCELLED_BY_BUYER
        )


class TestUnreadAndMarkRead:
    def test_unread_excludes_read_notifications(self):
        unread = NotificationFactory()
        NotificationFactory(read_at=timezone.now())

        assert list(Notification.objects.unread()) == [unread]

    def test_mark_read_updates_only_unread_and_returns_the_count(self):
        already_read_at = timezone.now()
        already_read = NotificationFactory(read_at=already_read_at)
        NotificationFactory.create_batch(2)

        marked = Notification.objects.mark_read()

        assert marked == 2
        assert not Notification.objects.unread().exists()
        already_read.refresh_from_db()
        assert already_read.read_at == already_read_at

    def test_mark_read_on_an_empty_queryset_returns_zero(self):
        assert Notification.objects.none().mark_read() == 0


class TestSetRead:
    def test_marks_read_now(self):
        notification = NotificationFactory()

        with time_machine.travel('2030-01-01 10:00', tick=False):
            notification.set_read(True)

        notification.refresh_from_db()
        assert notification.read_at.year == 2030

    def test_keeps_the_first_read_time(self):
        first_read = timezone.now() - timedelta(days=1)
        notification = NotificationFactory(read_at=first_read)

        notification.set_read(True)

        notification.refresh_from_db()
        assert notification.read_at == first_read

    def test_marks_unread(self):
        notification = NotificationFactory(read_at=timezone.now())

        notification.set_read(False)

        notification.refresh_from_db()
        assert notification.read_at is None
