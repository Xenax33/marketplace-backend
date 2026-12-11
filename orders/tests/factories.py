from decimal import Decimal

import factory

from listings.tests.factories import ListingFactory
from orders.models import Order, OrderItem, OrderStatusHistory
from payments.models import Payment
from users.tests.factories import UserFactory


class OrderFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Order

    buyer = factory.SubFactory(UserFactory)
    seller = factory.SubFactory(UserFactory)
    total_amount = Decimal('99.99')
    shipping_full_name = factory.Faker('name')
    shipping_phone_number = '+923001234567'
    shipping_line1 = factory.Faker('street_address')
    shipping_city = factory.Faker('city')
    shipping_country = 'PK'


class OrderItemFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = OrderItem

    order = factory.SubFactory(OrderFactory)
    listing = factory.SubFactory(
        ListingFactory, seller=factory.SelfAttribute('..order.seller')
    )
    listing_title = factory.SelfAttribute('listing.title')
    unit_price = factory.SelfAttribute('listing.price')
    quantity = 1


class PaymentFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Payment

    order = factory.SubFactory(OrderFactory)
    method = Payment.Method.COD
    status = Payment.Status.PENDING
    amount = factory.SelfAttribute('order.total_amount')


class OrderStatusHistoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = OrderStatusHistory

    order = factory.SubFactory(OrderFactory)
    to_status = Order.Status.PENDING
    changed_by = factory.SelfAttribute('order.buyer')
