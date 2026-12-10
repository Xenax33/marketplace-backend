import factory
from django.utils import timezone

from users.models import User

DEFAULT_PASSWORD = 'secret-pass-123'


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User

    class Params:
        unverified = factory.Trait(phone_verified_at=None)

    username = factory.Sequence(lambda n: f'user{n}')
    email = factory.LazyAttribute(lambda user: f'{user.username}@example.com')
    phone_verified_at = factory.LazyFunction(timezone.now)
    password = factory.django.Password(DEFAULT_PASSWORD)
