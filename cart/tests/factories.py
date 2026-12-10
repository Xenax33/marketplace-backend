import factory

from cart.models import CartItem
from listings.tests.factories import ListingFactory
from users.tests.factories import UserFactory


class CartItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CartItem

    user = factory.SubFactory(UserFactory)
    listing = factory.SubFactory(ListingFactory)
    quantity = 1
