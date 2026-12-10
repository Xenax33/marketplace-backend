import factory
from django.utils import timezone

from users.models import Address, User

DEFAULT_PASSWORD = 'secret-pass-123'


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User

    class Params:
        unverified = factory.Trait(email_verified_at=None)

    username = factory.Sequence(lambda n: f'user{n}')
    email = factory.LazyAttribute(lambda user: f'{user.username}@example.com')
    email_verified_at = factory.LazyFunction(timezone.now)
    password = factory.django.Password(DEFAULT_PASSWORD)


class AddressFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Address

    user = factory.SubFactory(UserFactory)
    full_name = factory.Faker('name')
    phone_number = factory.Sequence(lambda n: f'+1202555{n:04d}')
    line1 = factory.Faker('street_address')
    city = factory.Faker('city')
    postal_code = factory.Faker('postcode')
    country = 'US'
