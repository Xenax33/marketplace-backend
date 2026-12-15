from decimal import Decimal

import factory
from django.utils.text import slugify

from products.models import Category, Product, ProductImage
from users.tests.factories import UserFactory


class CategoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Category

    name = factory.Sequence(lambda n: f'Test Category {n}')
    slug = factory.LazyAttribute(lambda category: slugify(category.name))


class ProductFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Product

    seller = factory.SubFactory(UserFactory)
    category = factory.SubFactory(CategoryFactory)
    title = factory.Faker('sentence', nb_words=4)
    description = factory.Faker('paragraph')
    price = Decimal('99.99')
    quantity = 1
    condition = Product.Condition.USED
    city = factory.Faker('city')


class ProductImageFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = ProductImage

    product = factory.SubFactory(ProductFactory)
    image = factory.django.ImageField(filename='product.png')
    position = factory.Sequence(lambda n: n)
