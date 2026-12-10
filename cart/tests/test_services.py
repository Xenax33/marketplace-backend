from decimal import Decimal

import pytest

from cart.models import CartItem
from cart.services import get_cart
from cart.tests.factories import CartItemFactory
from listings.models import Listing
from listings.tests.factories import ListingFactory
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

UNAVAILABLE = CartItem.UnavailableReason.UNAVAILABLE
SOLD_OUT = CartItem.UnavailableReason.SOLD_OUT
NOT_ENOUGH_STOCK = CartItem.UnavailableReason.NOT_ENOUGH_STOCK


def test_groups_items_by_seller_with_subtotals(user):
    first_seller, second_seller = UserFactory.create_batch(2)
    CartItemFactory(
        user=user,
        quantity=2,
        listing=ListingFactory(
            seller=first_seller, price=Decimal('10.00'), quantity=5
        ),
    )
    CartItemFactory(
        user=user,
        listing=ListingFactory(seller=first_seller, price=Decimal('5.50')),
    )
    CartItemFactory(
        user=user,
        listing=ListingFactory(seller=second_seller, price=Decimal('100.00')),
    )

    cart = get_cart(user)

    assert [seller_cart.seller for seller_cart in cart.sellers] == [
        first_seller,
        second_seller,
    ]
    assert cart.sellers[0].subtotal == Decimal('25.50')
    assert cart.sellers[1].subtotal == Decimal('100.00')
    assert cart.total == Decimal('125.50')
    assert cart.item_count == 4


def test_empty_cart(user):
    cart = get_cart(user)

    assert cart.sellers == []
    assert cart.total == Decimal('0.00')
    assert cart.item_count == 0


def test_excludes_other_users_items(user):
    CartItemFactory()

    assert get_cart(user).sellers == []


@pytest.mark.parametrize(
    ('make_unavailable', 'reason'),
    [
        (lambda item: setattr(item.listing, 'status', 'hidden'), UNAVAILABLE),
        (lambda item: setattr(item.listing, 'quantity', 0), SOLD_OUT),
        (lambda item: setattr(item, 'quantity', 9), NOT_ENOUGH_STOCK),
        (lambda item: item.listing.seller.soft_delete(), UNAVAILABLE),
        (lambda item: item.listing.category.soft_delete(), UNAVAILABLE),
        (
            lambda item: setattr(item.listing.seller, 'is_active', False),
            UNAVAILABLE,
        ),
    ],
)
def test_unavailable_items_are_flagged_and_left_out_of_totals(
    user, make_unavailable, reason
):
    item = CartItemFactory(
        user=user, listing=ListingFactory(price=Decimal('20.00'), quantity=1)
    )
    make_unavailable(item)
    item.listing.seller.save()
    item.listing.save()
    item.save()

    cart = get_cart(user)

    [cart_item] = cart.sellers[0].items
    assert cart_item.unavailable_reason == reason
    assert cart_item.is_available is False
    assert cart.sellers[0].subtotal == Decimal('0.00')
    assert cart.total == Decimal('0.00')


def test_deleting_listing_removes_it_from_carts(user):
    item = CartItemFactory(user=user)

    item.listing.delete()

    assert CartItem.all_objects.get(pk=item.pk).is_deleted
    assert get_cart(user).sellers == []


def test_bulk_deleting_listings_removes_them_from_carts(user):
    item = CartItemFactory(user=user)

    Listing.objects.filter(pk=item.listing_id).delete()

    assert CartItem.all_objects.get(pk=item.pk).is_deleted


def test_cart_item_str(user):
    item = CartItemFactory(user=user, quantity=3)

    assert str(item) == f'3 x listing {item.listing_id}'
