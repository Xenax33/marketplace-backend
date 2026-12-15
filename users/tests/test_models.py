import pytest
from django.core.exceptions import ValidationError
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken

from users.models import User
from users.tests.factories import AddressFactory, UserFactory

pytestmark = pytest.mark.django_db


@pytest.fixture
def deleted_user():
    user = User.objects.create_user(
        email='ghost@example.com',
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

    @pytest.mark.parametrize(
        ('raw', 'stored'),
        [
            ('Saad@Example.COM', 'saad@example.com'),
            ('saad@example.com', 'saad@example.com'),
        ],
    )
    def test_lowercases_the_email(self, raw, stored):
        user = User(email=raw, username='saad')

        user.clean()

        assert user.email == stored


class TestAddressStr:
    def test_shows_name_street_and_city(self):
        address = AddressFactory.build(
            full_name='Saad Akbar', line1='12 Mall Road', city='Lahore'
        )

        assert str(address) == 'Saad Akbar, 12 Mall Road, Lahore'


class TestUserValidateUnique:
    def test_rejects_email_of_deleted_user(self, deleted_user):
        candidate = User(email=deleted_user.email, username='fresh')

        with pytest.raises(ValidationError, match='email') as error:
            candidate.validate_unique()

        assert set(error.value.message_dict) == {'email'}

    def test_rejects_email_case_insensitively(self, deleted_user):
        candidate = User(email='GHOST@Example.com', username='fresh')

        with pytest.raises(ValidationError, match='email') as error:
            candidate.validate_unique()

        assert set(error.value.message_dict) == {'email'}

    def test_rejects_username_of_deleted_user_case_insensitively(
        self, deleted_user
    ):
        candidate = User(email='fresh@example.com', username='ghost')

        with pytest.raises(ValidationError, match='username') as error:
            candidate.validate_unique()

        assert set(error.value.message_dict) == {'username'}

    def test_accepts_unused_values(self, deleted_user):
        User(email='fresh@example.com', username='fresh').validate_unique()

    def test_accepts_own_values_with_changed_username_case(self, user):
        user.username = user.username.upper()

        user.validate_unique()

    def test_skips_excluded_fields(self, deleted_user):
        candidate = User(email=deleted_user.email, username='ghost')

        candidate.validate_unique(exclude={'email', 'username'})

    def test_rejects_email_and_username_of_live_user(self, user):
        candidate = User(email=user.email, username=user.username.upper())

        with pytest.raises(ValidationError, match='already exists') as error:
            candidate.validate_unique()

        assert set(error.value.message_dict) == {'email', 'username'}

    def test_phone_numbers_may_be_shared(self, user):
        user.phone_number = '+14155550190'
        user.save(update_fields=['phone_number'])
        candidate = User(
            email='fresh@example.com',
            username='fresh',
            phone_number='+14155550190',
        )

        candidate.validate_unique()


class TestUserEmail:
    @pytest.mark.parametrize(
        'raw', ['not-an-email', 'saad@', '@example.com', 'saad example.com']
    )
    def test_full_clean_rejects_invalid_email(self, raw):
        candidate = User(email=raw, username='fresh', password='x')

        with pytest.raises(ValidationError, match='email') as error:
            candidate.full_clean()

        assert set(error.value.message_dict) == {'email'}

    def test_full_clean_requires_an_email(self):
        candidate = User(username='fresh', password='x')

        with pytest.raises(ValidationError, match='email') as error:
            candidate.full_clean()

        assert set(error.value.message_dict) == {'email'}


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
            email='fresh@example.com',
            username='fresh',
            password='secret-pass-123',
            phone_number=raw,
        )

        user.refresh_from_db()
        assert str(user.phone_number) == stored

    def test_is_optional(self):
        user = User.objects.create_user(
            email='fresh@example.com',
            username='fresh',
            password='secret-pass-123',
        )

        user.full_clean()
        assert not user.phone_number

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
            email='fresh@example.com',
            username='fresh',
            password='secret-pass-123',
            phone_number=raw,
        )

        with pytest.raises(ValidationError, match='phone number') as error:
            candidate.full_clean()

        assert set(error.value.message_dict) == {'phone_number'}


class TestUserMarkEmailVerified:
    def test_sets_verified_time_and_last_login(self):
        user = UserFactory(email_verified_at=None, last_login=None)

        user.mark_email_verified()

        user.refresh_from_db()
        assert user.email_verified_at is not None
        assert user.last_login is not None


class TestUserDeleteAccount:
    def test_soft_deletes_and_revokes_every_refresh_token(self, user):
        tokens = [RefreshToken.for_user(user) for _ in range(2)]

        user.delete_account()

        assert User.all_objects.get(pk=user.pk).is_deleted
        assert (
            BlacklistedToken.objects.filter(
                token__jti__in=[token['jti'] for token in tokens]
            ).count()
            == 2
        )

    def test_already_revoked_tokens_are_not_a_problem(self, user):
        token = RefreshToken.for_user(user)
        token.blacklist()

        user.delete_account()

        assert BlacklistedToken.objects.count() == 1

    def test_other_users_tokens_stay_valid(self, user):
        RefreshToken.for_user(UserFactory())

        user.delete_account()

        assert not BlacklistedToken.objects.exists()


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
