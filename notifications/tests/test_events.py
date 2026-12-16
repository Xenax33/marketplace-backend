from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from cart.tests.factories import CartItemFactory
from notifications.models import Notification
from orders.models import Order
from orders.tests.factories import OrderFactory, PaymentFactory
from products.tests.factories import ProductFactory
from users.tests.factories import AddressFactory, UserFactory

pytestmark = pytest.mark.django_db

TEST_CARD = {'number': '4242424242424242'}
DECLINED_CARD = {'number': '4000000000000002'}


class NotificationEventTest:
    def fill_cart(self, buyer, *sellers):
        AddressFactory(user=buyer)
        for seller in sellers:
            product = ProductFactory(seller=seller, price=Decimal('10.00'))
            CartItemFactory(user=buyer, product=product)


class TestCheckoutNotifications(NotificationEventTest):
    def test_each_seller_is_told_about_their_new_order(self, user):
        first_seller, second_seller = UserFactory.create_batch(2)
        self.fill_cart(user, first_seller, second_seller)

        orders = Order.objects.checkout(
            user,
            'card',
            Decimal('20.00'),
            TEST_CARD,
        )

        notifications = Notification.objects.order_by('pk')
        assert [n.recipient for n in notifications] == [
            first_seller,
            second_seller,
        ]
        first = notifications[0]
        assert first.notification_type == Notification.Type.NEW_ORDER
        assert first.order == orders[0]
        assert first.message == (
            f'New order #{orders[0].pk} from {user.username}: $10.00.'
        )
        assert first.is_read is False

    def test_failed_checkout_sends_nothing(self, user):
        self.fill_cart(user, UserFactory())

        with pytest.raises(ValidationError, match='declined'):
            Order.objects.checkout(
                user,
                'card',
                Decimal('10.00'),
                DECLINED_CARD,
            )

        assert not Notification.objects.exists()


class TestStatusChangeNotifications(NotificationEventTest):
    def test_seller_changes_notify_the_buyer(self):
        order = OrderFactory()
        PaymentFactory(order=order)

        order.change_status(
            Order.Status.CONFIRMED,
            order.seller,
            Order.SELLER_TRANSITIONS,
        )

        notification = Notification.objects.get()
        assert notification.recipient == order.buyer
        assert notification.notification_type == (
            Notification.Type.ORDER_STATUS_CHANGED
        )
        assert notification.message == f'Your order #{order.pk} was confirmed.'

    def test_buyer_cancel_notifies_the_seller(self):
        order = OrderFactory()
        PaymentFactory(order=order)

        order.change_status(
            Order.Status.CANCELLED,
            order.buyer,
            Order.BUYER_TRANSITIONS,
        )

        notification = Notification.objects.get()
        assert notification.recipient == order.seller
        assert notification.notification_type == (
            Notification.Type.ORDER_CANCELLED_BY_BUYER
        )
        assert notification.message == (
            f'{order.buyer.username} cancelled order #{order.pk}.'
        )

    def test_rejected_change_sends_nothing(self):
        order = OrderFactory()

        with pytest.raises(ValidationError, match="Can't change"):
            order.change_status(
                Order.Status.DELIVERED,
                order.seller,
                Order.SELLER_TRANSITIONS,
            )

        assert not Notification.objects.exists()

    def test_delivery_notifies_the_buyer(self):
        order = OrderFactory(status=Order.Status.DISPATCHED)
        PaymentFactory(order=order)

        order.change_status(
            Order.Status.DELIVERED,
            order.seller,
            Order.SELLER_TRANSITIONS,
        )

        notification = Notification.objects.get()
        assert notification.recipient == order.buyer
        assert notification.order == order
        assert notification.message == f'Your order #{order.pk} was delivered.'

    def test_seller_cancel_notifies_the_buyer_not_the_seller(self):
        order = OrderFactory()
        PaymentFactory(order=order)

        order.change_status(
            Order.Status.CANCELLED,
            order.seller,
            Order.SELLER_TRANSITIONS,
        )

        notification = Notification.objects.get()
        assert notification.recipient == order.buyer
        assert notification.notification_type == (
            Notification.Type.ORDER_STATUS_CHANGED
        )
