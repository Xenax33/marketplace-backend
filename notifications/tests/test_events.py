from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.urls import reverse
from rest_framework import status

from cart.tests.factories import CartItemFactory
from notifications.models import Notification
from orders.models import Order
from orders.tests.factories import (
    OrderFactory,
    OrderItemFactory,
    PaymentFactory,
)
from products.models import Product
from products.tests.factories import ProductFactory
from users.models import User
from users.tests.factories import AddressFactory, UserFactory
from wishlist.tests.factories import WishlistItemFactory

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


class WishlistNotificationTest:
    @pytest.fixture(autouse=True)
    def set_up(self, user, auth_client):
        self.seller = user
        self.seller_client = auth_client
        self.wishlister = UserFactory()
        self.product = ProductFactory(
            seller=self.seller, price=Decimal('120.00'), quantity=0
        )
        WishlistItemFactory(user=self.wishlister, product=self.product)

    def reload(self):
        return Product.all_objects.get(pk=self.product.pk)

    def edit(self, **changes):
        return self.seller_client.patch(
            reverse('my_product_detail', args=[self.product.pk]),
            changes,
            format='json',
        )

    def wishlist_notifications(self):
        return Notification.objects.filter(
            notification_type__in=[
                Notification.Type.WISHLIST_BACK_IN_STOCK,
                Notification.Type.WISHLIST_PRICE_DROP,
            ]
        )


class TestBackInStockNotifications(WishlistNotificationTest):
    def test_seller_restock_tells_the_wishlister(self):
        response = self.edit(quantity=3)

        assert response.status_code == status.HTTP_200_OK
        notification = self.wishlist_notifications().get()
        assert notification.recipient == self.wishlister
        assert notification.notification_type == (
            Notification.Type.WISHLIST_BACK_IN_STOCK
        )
        assert notification.product == self.product
        assert notification.message == (
            f'"{self.product.title}" is back in stock.'
        )

    def test_cancelled_order_restock_tells_the_wishlister(self):
        order = OrderFactory(seller=self.seller)
        OrderItemFactory(order=order, product=self.product, quantity=2)
        PaymentFactory(order=order)

        order.change_status(
            Order.Status.CANCELLED, order.buyer, Order.BUYER_TRANSITIONS
        )

        notification = self.wishlist_notifications().get()
        assert notification.recipient == self.wishlister
        assert notification.notification_type == (
            Notification.Type.WISHLIST_BACK_IN_STOCK
        )

    def test_every_wishlister_is_told_once(self):
        other = UserFactory()
        WishlistItemFactory(user=other, product=self.product)

        self.edit(quantity=3)

        assert sorted(
            self.wishlist_notifications().values_list(
                'recipient_id', flat=True
            )
        ) == sorted([self.wishlister.pk, other.pk])

    def test_restock_with_a_lower_price_sends_only_back_in_stock(self):
        self.edit(quantity=3, price='99.00')

        notification = self.wishlist_notifications().get()
        assert notification.notification_type == (
            Notification.Type.WISHLIST_BACK_IN_STOCK
        )

    def test_saving_again_does_not_repeat_it(self):
        product = self.reload()
        product.add_stock(2)

        product.add_stock(1)

        assert self.wishlist_notifications().count() == 1

    def test_restock_while_hidden_sends_nothing(self):
        self.edit(status=Product.Status.HIDDEN)

        self.edit(quantity=3)

        assert self.reload().status == Product.Status.HIDDEN
        assert not self.wishlist_notifications().exists()

    def test_selling_out_sends_nothing(self):
        product = self.reload()
        product.add_stock(2)
        self.wishlist_notifications().delete()

        product.remove_stock(2)

        assert self.reload().status == Product.Status.SOLD_OUT
        assert not self.wishlist_notifications().exists()


class TestPriceDropNotifications(WishlistNotificationTest):
    @pytest.fixture(autouse=True)
    def in_stock(self, set_up):
        self.reload().add_stock(3)
        self.wishlist_notifications().delete()

    def test_lower_price_tells_the_wishlister(self):
        response = self.edit(price='99.00')

        assert response.status_code == status.HTTP_200_OK
        notification = self.wishlist_notifications().get()
        assert notification.recipient == self.wishlister
        assert notification.notification_type == (
            Notification.Type.WISHLIST_PRICE_DROP
        )
        assert notification.product == self.product
        assert notification.message == (
            f'"{self.product.title}" dropped from $120.00 to $99.00.'
        )

    @pytest.mark.parametrize(
        'changes',
        [
            {'price': '150.00'},
            {'price': '120.00'},
            {'title': 'Renamed'},
            {'quantity': 10},
        ],
        ids=['price rise', 'same price', 'other field', 'more stock'],
    )
    def test_other_edits_send_nothing(self, changes):
        response = self.edit(**changes)

        assert response.status_code == status.HTTP_200_OK
        assert not self.wishlist_notifications().exists()

    def test_drop_while_hidden_sends_nothing(self):
        self.edit(status=Product.Status.HIDDEN)

        self.edit(price='99.00')

        assert not self.wishlist_notifications().exists()

    def test_unhiding_sends_nothing(self):
        self.edit(status=Product.Status.HIDDEN)

        self.edit(status=Product.Status.ACTIVE)

        assert not self.wishlist_notifications().exists()

    def test_drop_while_sold_out_sends_nothing(self):
        self.edit(quantity=0)

        self.edit(price='99.00')

        assert not self.wishlist_notifications().exists()

    @pytest.mark.parametrize(
        'hide_from_public',
        [
            lambda product: User.objects.filter(pk=product.seller_id).update(
                is_active=False
            ),
            lambda product: product.category.delete(),
        ],
        ids=['banned seller', 'deleted category'],
    )
    def test_drop_on_a_product_nobody_can_see_sends_nothing(
        self, hide_from_public
    ):
        product = self.reload()
        hide_from_public(product)
        product = self.reload()

        product.price = Decimal('99.00')
        product.save(update_fields=['price', 'updated_at'])

        assert not self.wishlist_notifications().exists()

    def test_deleted_product_sends_nothing(self):
        product = self.reload()
        product.delete()

        product.price = Decimal('99.00')
        product.save(update_fields=['price', 'updated_at'])

        assert not self.wishlist_notifications().exists()

    @pytest.mark.parametrize(
        'leave',
        [
            lambda wishlister: wishlister.delete(),
            lambda wishlister: User.objects.filter(pk=wishlister.pk).update(
                is_active=False
            ),
            lambda wishlister: wishlister.wishlist_items.all().delete(),
        ],
        ids=['deleted account', 'banned account', 'removed item'],
    )
    def test_former_wishlisters_are_not_told(self, leave):
        leave(self.wishlister)

        self.edit(price='99.00')

        assert not self.wishlist_notifications().exists()
