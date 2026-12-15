import pytest
from django.core.exceptions import ValidationError
from django.db import OperationalError

from users.models import Address, User
from users.tests.factories import AddressFactory, UserFactory

pytestmark = pytest.mark.django_db

ADDRESS_FIELDS = {
    'full_name': 'Saad Akbar',
    'phone_number': '+923001234567',
    'line1': '12 Mall Road',
    'city': 'Lahore',
    'country': 'PK',
}


class TestCreateUser:
    def test_hashes_password(self):
        user = User.objects.create_user(
            phone_number='+14155550102',
            username='bob',
            password='secret-pass-123',
        )

        assert user.password != 'secret-pass-123'
        assert user.check_password('secret-pass-123')
        assert not user.is_staff
        assert not user.is_superuser

    def test_stores_phone_number_in_e164(self):
        user = User.objects.create_user(
            phone_number='+1 (415) 555-0103',
            username='carol',
            password='secret-pass-123',
        )

        user.refresh_from_db()
        assert str(user.phone_number) == '+14155550103'


class TestCreateSuperuser:
    def test_sets_admin_flags(self):
        user = User.objects.create_superuser(
            phone_number='+14155550104',
            username='admin',
            password='secret-pass-123',
        )

        assert user.is_staff
        assert user.is_superuser
        assert user.phone_verified_at is not None

    def test_rejects_non_superuser(self):
        with pytest.raises(ValueError, match='is_superuser=True'):
            User.objects.create_superuser(
                phone_number='+14155550106',
                username='admin',
                password='secret-pass-123',
                is_superuser=False,
            )

    def test_rejects_non_staff(self):
        with pytest.raises(ValueError, match='is_staff=True'):
            User.objects.create_superuser(
                phone_number='+14155550105',
                username='admin',
                password='secret-pass-123',
                is_staff=False,
            )


class TestGetByNaturalKey:
    def test_soft_deleted_user_cannot_be_found_for_login(self, user):
        user.soft_delete()

        with pytest.raises(User.DoesNotExist):
            User.objects.get_by_natural_key(str(user.phone_number))


class TestRegister:
    def test_creates_unverified_user_with_hashed_password(self):
        user = User.objects.register(
            phone_number='+14155550111', username='newbie', password='pass-1'
        )

        assert user.pk is not None
        assert user.phone_verified_at is None
        assert user.check_password('pass-1')
        assert not user.is_staff

    def test_overwrites_existing_unverified_account(self):
        existing = UserFactory(phone_verified_at=None, username='old')

        user = User.objects.register(
            phone_number=existing.phone_number,
            username='renamed',
            password='pass-2',
        )

        assert user.pk == existing.pk
        user.refresh_from_db()
        assert user.username == 'renamed'
        assert user.check_password('pass-2')
        assert User.all_objects.count() == 1

    def test_restores_a_soft_deleted_unverified_account(self):
        existing = UserFactory(phone_verified_at=None)
        existing.soft_delete()

        user = User.objects.register(
            phone_number=existing.phone_number,
            username='back',
            password='pass-3',
        )

        user.refresh_from_db()
        assert not user.is_deleted


class TestAddressCreateForUser:
    def test_creates_the_users_address(self, user):
        address = Address.objects.create_for_user(user, **ADDRESS_FIELDS)

        assert address.user == user
        assert Address.objects.get() == address

    def test_rejects_a_second_address(self, user):
        AddressFactory(user=user)

        with pytest.raises(
            ValidationError, match='You already have an address.'
        ):
            Address.objects.create_for_user(user, **ADDRESS_FIELDS)

        assert Address.objects.count() == 1

    def test_soft_deleted_address_does_not_count(self, user):
        AddressFactory(user=user).soft_delete()

        Address.objects.create_for_user(user, **ADDRESS_FIELDS)

        assert Address.objects.filter(user=user).count() == 1

    def test_failed_insert_rolls_back_and_releases_the_lock(
        self, user, monkeypatch
    ):
        def failing_create(**fields):
            raise OperationalError('connection lost')

        with monkeypatch.context() as patch:
            patch.setattr(Address.objects, 'create', failing_create)
            with pytest.raises(OperationalError, match='connection lost'):
                Address.objects.create_for_user(user, **ADDRESS_FIELDS)

        assert not Address.objects.exists()
        Address.objects.create_for_user(user, **ADDRESS_FIELDS)
        assert Address.objects.count() == 1
