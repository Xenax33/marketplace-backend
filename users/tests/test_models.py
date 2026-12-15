import pytest
from django.core.exceptions import ValidationError

from users.models import User

pytestmark = pytest.mark.django_db


@pytest.fixture
def deleted_user():
    user = User.objects.create_user(
        phone_number='+14155550177',
        username='Ghost',
        password='secret-pass-123',
    )
    user.soft_delete()
    return user


class TestUserValidateUnique:
    def test_rejects_phone_number_of_deleted_user(self, deleted_user):
        candidate = User(
            phone_number=deleted_user.phone_number, username='fresh'
        )

        with pytest.raises(ValidationError, match='phone number') as error:
            candidate.validate_unique()

        assert set(error.value.message_dict) == {'phone_number'}

    def test_rejects_username_of_deleted_user_case_insensitively(
        self, deleted_user
    ):
        candidate = User(phone_number='+14155550178', username='ghost')

        with pytest.raises(ValidationError, match='username') as error:
            candidate.validate_unique()

        assert set(error.value.message_dict) == {'username'}

    def test_accepts_unused_values(self, deleted_user):
        User(phone_number='+14155550178', username='fresh').validate_unique()

    def test_accepts_own_values_with_changed_username_case(self, user):
        user.username = user.username.upper()

        user.validate_unique()

    def test_skips_excluded_fields(self, deleted_user):
        candidate = User(
            phone_number=deleted_user.phone_number, username='ghost'
        )

        candidate.validate_unique(exclude={'phone_number', 'username'})
