import factory

from products.tests.factories import ProductFactory
from users.tests.factories import UserFactory
from wishlist.models import WishlistItem


class WishlistItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = WishlistItem

    user = factory.SubFactory(UserFactory)
    product = factory.SubFactory(ProductFactory)
