import pytest

from users.models import User


@pytest.fixture
def user(db):
    return User.objects.create_user(
        phone_number='+14155550101',
        username='alice',
        password='secret-pass-123',
    )
