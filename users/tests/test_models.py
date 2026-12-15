import pytest
from django.core.exceptions import ValidationError

from users.models import User
from users.tests.factories import UserFactory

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


class TestUserStr:
    def test_is_username(self, user):
        assert str(user) == user.username


class TestUserClean:
    @pytest.mark.parametrize('username', ['me', 'Me', 'ME'])
    def test_rejects_reserved_usernames(self, username):
        user = User(phone_number='+14155550178', username=username)

        with pytest.raises(ValidationError, match='reserved') as error:
            user.clean()

        assert error.value.message_dict == {
            'username': ['This username is reserved.']
        }

    @pytest.mark.parametrize('username', ['meow', 'mee', 'saad'])
    def test_accepts_other_usernames(self, username):
        User(phone_number='+14155550178', username=username).clean()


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

    def test_rejects_phone_number_and_username_of_live_user(self, user):
        candidate = User(
            phone_number=user.phone_number, username=user.username.upper()
        )

        with pytest.raises(ValidationError, match='already exists') as error:
            candidate.validate_unique()

        assert set(error.value.message_dict) == {'phone_number', 'username'}


class TestUserPhoneNumber:
    @pytest.mark.parametrize(
        ('raw', 'stored'),
        [
            ('+14155550102', '+14155550102'),
            ('+1 (415) 555-0103', '+14155550103'),
            ('+1.415.555.0104', '+14155550104'),
            ('+1-415-555-0105', '+14155550105'),
            (' +14155550106 ', '+14155550106'),
            ('+92 300 1234567', '+923001234567'),
            ('+44 20 7946 0958', '+442079460958'),
        ],
    )
    def test_is_stored_in_e164(self, raw, stored):
        user = User.objects.create_user(
            phone_number=raw, username='fresh', password='secret-pass-123'
        )

        user.refresh_from_db()
        assert str(user.phone_number) == stored

    @pytest.mark.parametrize(
        'raw',
        [
            '4155550107',
            '+1415555010',
            '+141555501071234',
            '+999 1234567',
            '<script>',
            '+',
        ],
    )
    def test_full_clean_rejects_invalid_number(self, raw):
        candidate = User(
            phone_number=raw, username='fresh', password='secret-pass-123'
        )

        with pytest.raises(ValidationError, match='phone number') as error:
            candidate.full_clean()

        assert set(error.value.message_dict) == {'phone_number'}


class TestUserMarkPhoneVerified:
    def test_sets_verified_time_and_last_login(self):
        user = UserFactory(phone_verified_at=None, last_login=None)

        user.mark_phone_verified()

        user.refresh_from_db()
        assert user.phone_verified_at is not None
        assert user.last_login is not None


class TestUserRecordLogin:
    def test_updates_last_login(self, user):
        user.record_login()

        user.refresh_from_db()
        assert user.last_login is not None
        assert not user.is_deleted

    def test_restores_soft_deleted_user(self, user):
        user.soft_delete()

        user.record_login()

        user.refresh_from_db()
        assert not user.is_deleted
        assert user.last_login is not None
