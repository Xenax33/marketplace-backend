import pytest
from django.core.exceptions import ValidationError

from cart.models import CartItem
from cart.tests.factories import CartItemFactory
from products.tests.factories import ProductFactory

pytestmark = pytest.mark.django_db


class TestCartItemAdd:
    def test_creates_a_row_for_a_new_product(self, user):
        product = ProductFactory(quantity=5)

        item = CartItem.objects.add(user, product, 2)

        assert item.quantity == 2
        assert list(CartItem.objects.filter(user=user)) == [item]

    def test_adding_again_increases_the_same_row(self, user):
        product = ProductFactory(quantity=5)
        first = CartItem.objects.add(user, product, 2)

        second = CartItem.objects.add(user, product, 3)

        assert second.pk == first.pk
        second.refresh_from_db()
        assert second.quantity == 5

    def test_can_fill_the_cart_up_to_the_stock(self, user):
        product = ProductFactory(quantity=3)

        item = CartItem.objects.add(user, product, 3)

        assert item.quantity == 3

    @pytest.mark.parametrize(
        ('in_cart', 'adding', 'message'),
        [
            (0, 4, 'Only 3 available (0 already in your cart).'),
            (2, 2, 'Only 3 available (2 already in your cart).'),
        ],
    )
    def test_rejects_more_than_the_stock(self, user, in_cart, adding, message):
        product = ProductFactory(quantity=3)
        if in_cart:
            CartItemFactory(user=user, product=product, quantity=in_cart)

        with pytest.raises(ValidationError, match='Only 3 available') as error:
            CartItem.objects.add(user, product, adding)

        assert error.value.message_dict == {'quantity': [message]}

    def test_rejected_add_leaves_the_cart_unchanged(self, user):
        product = ProductFactory(quantity=3)
        item = CartItemFactory(user=user, product=product, quantity=2)

        with pytest.raises(ValidationError, match='Only 3 available'):
            CartItem.objects.add(user, product, 2)

        item.refresh_from_db()
        assert item.quantity == 2

    def test_other_users_rows_are_separate(self, user):
        product = ProductFactory(quantity=5)
        CartItemFactory(product=product, quantity=4)

        item = CartItem.objects.add(user, product, 5)

        assert item.quantity == 5
        assert CartItem.objects.filter(product=product).count() == 2

    def test_soft_deleted_row_starts_a_new_one(self, user):
        product = ProductFactory(quantity=5)
        old = CartItemFactory(user=user, product=product, quantity=4)
        old.soft_delete()

        item = CartItem.objects.add(user, product, 1)

        assert item.pk != old.pk
        assert item.quantity == 1
