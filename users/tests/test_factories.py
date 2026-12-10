import pytest

from users.tests.factories import DEFAULT_PASSWORD, UserFactory

pytestmark = pytest.mark.django_db


def test_user_factory_creates_unique_users():
    first, second = UserFactory.create_batch(2)

    assert first.username != second.username
    assert first.email != second.email


def test_user_factory_hashes_default_password():
    user = UserFactory()

    assert user.check_password(DEFAULT_PASSWORD)
