import pytest

from users.tests.factories import DEFAULT_PASSWORD, UserFactory

pytestmark = pytest.mark.django_db


class TestUserFactory:
    def test_creates_unique_users(self):
        first, second = UserFactory.create_batch(2)

        assert first.username != second.username
        assert first.phone_number != second.phone_number

    def test_hashes_default_password(self):
        user = UserFactory()

        assert user.check_password(DEFAULT_PASSWORD)

    def test_creates_valid_users(self):
        for user in UserFactory.create_batch(3):
            user.full_clean()
