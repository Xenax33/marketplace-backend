import factory

from orders.models import Order
from orders.tests.factories import OrderFactory
from reviews.models import Review


class ReviewFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Review

    order = factory.SubFactory(OrderFactory, status=Order.Status.DELIVERED)
    rating = 5
    comment = factory.Faker('sentence')
