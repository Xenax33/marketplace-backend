import factory

from users.models import User

DEFAULT_PASSWORD = 'secret-pass-123'


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User

    username = factory.Sequence(lambda n: f'user{n}')
    phone_number = factory.Sequence(lambda n: f'+1415555{n:04d}')
    password = factory.django.Password(DEFAULT_PASSWORD)
