import factory

from users.models import User

DEFAULT_PASSWORD = 'secret-pass-123'


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User

    username = factory.Sequence(lambda n: f'user{n}')
    email = factory.LazyAttribute(lambda user: f'{user.username}@example.com')
    password = factory.django.Password(DEFAULT_PASSWORD)
