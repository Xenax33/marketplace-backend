from decimal import Decimal

import factory
from django.utils.text import slugify

from listings.models import Category, Listing, ListingImage
from users.tests.factories import UserFactory


class CategoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Category

    name = factory.Sequence(lambda n: f'Test Category {n}')
    slug = factory.LazyAttribute(lambda category: slugify(category.name))


class ListingFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Listing

    seller = factory.SubFactory(UserFactory)
    category = factory.SubFactory(CategoryFactory)
    title = factory.Faker('sentence', nb_words=4)
    description = factory.Faker('paragraph')
    price = Decimal('99.99')
    quantity = 1
    condition = Listing.Condition.USED
    city = factory.Faker('city')


class ListingImageFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ListingImage

    listing = factory.SubFactory(ListingFactory)
    image = 'image/upload/v1/test/listing.png'
    position = factory.Sequence(lambda n: n)
