import pytest
from django.core.exceptions import ValidationError

from orders.models import Order
from orders.tests.factories import (
    OrderFactory,
    OrderItemFactory,
    PaymentFactory,
)
from products.tests.factories import ProductFactory

pytestmark = pytest.mark.django_db

SELLER = Order.SELLER_TRANSITIONS
BUYER = Order.BUYER_TRANSITIONS


class TestChangeStatus:
    def test_applies_an_allowed_change_and_records_history(self):
        order = OrderFactory()

        order.change_status(Order.Status.CONFIRMED, order.seller, SELLER)

        order.refresh_from_db()
        assert order.status == Order.Status.CONFIRMED
        entry = order.status_history.get()
        assert (entry.from_status, entry.to_status) == ('pending', 'confirmed')
        assert entry.changed_by == order.seller

    @pytest.mark.parametrize(
        ('current', 'new', 'transitions'),
        [
            ('pending', 'delivered', SELLER),
            ('delivered', 'cancelled', SELLER),
            ('cancelled', 'confirmed', SELLER),
            ('confirmed', 'cancelled', BUYER),
        ],
    )
    def test_rejects_a_change_the_role_may_not_make(
        self, current, new, transitions
    ):
        order = OrderFactory(status=current)

        with pytest.raises(ValidationError, match="Can't change") as error:
            order.change_status(new, order.seller, transitions)

        assert error.value.message_dict == {
            'status': [f"Can't change a {current} order to {new}."]
        }
        order.refresh_from_db()
        assert order.status == current
        assert not order.status_history.exists()

    def test_uses_the_stored_status_not_a_stale_copy(self):
        order = OrderFactory()
        stale = Order.objects.get(pk=order.pk)
        order.change_status(Order.Status.CANCELLED, order.buyer, BUYER)

        with pytest.raises(ValidationError, match='cancelled order'):
            stale.change_status(Order.Status.CONFIRMED, order.seller, SELLER)


class TestRestoreStock:
    def test_puts_every_item_back(self):
        order = OrderFactory()
        first = OrderItemFactory(
            order=order, quantity=2, product=ProductFactory(quantity=0)
        )
        second = OrderItemFactory(
            order=order, quantity=1, product=ProductFactory(quantity=4)
        )
        PaymentFactory(order=order)

        order.restore_stock()

        first.product.refresh_from_db()
        second.product.refresh_from_db()
        assert first.product.quantity == 2
        assert second.product.quantity == 5

    def test_restores_stock_of_a_soft_deleted_product(self):
        order = OrderFactory()
        item = OrderItemFactory(
            order=order, quantity=3, product=ProductFactory(quantity=1)
        )
        item.product.soft_delete()

        order.restore_stock()

        item.product.refresh_from_db()
        assert item.product.quantity == 4
