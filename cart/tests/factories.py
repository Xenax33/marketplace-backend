import factory

from cart.models import CartItem
from products.tests.factories import ProductFactory
from users.tests.factories import UserFactory


class CartItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = CartItem

    user = factory.SubFactory(UserFactory)
    product = factory.SubFactory(ProductFactory)
    quantity = 1
