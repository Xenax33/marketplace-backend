import pytest

from users.models import User


@pytest.fixture
def user(db):
    return User.objects.create_user(
        email='alice@example.com',
        username='alice',
        password='secret-pass-123',
    )
