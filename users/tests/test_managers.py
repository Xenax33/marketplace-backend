import pytest

from users.models import PhoneOTP, User
from users.tests.factories import AddressFactory

pytestmark = pytest.mark.django_db


def test_create_user_hashes_password():
    user = User.objects.create_user(
        phone_number='+14155550102',
        username='bob',
        password='secret-pass-123',
    )

    assert user.password != 'secret-pass-123'
    assert user.check_password('secret-pass-123')
    assert not user.is_staff
    assert not user.is_superuser


def test_create_user_stores_phone_number_in_e164():
    user = User.objects.create_user(
        phone_number='+1 (415) 555-0103',
        username='carol',
        password='secret-pass-123',
    )

    user.refresh_from_db()
    assert str(user.phone_number) == '+14155550103'


def test_create_superuser_sets_admin_flags():
    user = User.objects.create_superuser(
        phone_number='+14155550104',
        username='admin',
        password='secret-pass-123',
    )

    assert user.is_staff
    assert user.is_superuser
    assert user.phone_verified_at is not None


def test_create_superuser_rejects_non_superuser():
    with pytest.raises(ValueError, match='is_superuser=True'):
        User.objects.create_superuser(
            phone_number='+14155550106',
            username='admin',
            password='secret-pass-123',
            is_superuser=False,
        )


def test_user_str_is_username(user):
    assert str(user) == user.username


def test_create_superuser_rejects_non_staff():
    with pytest.raises(ValueError, match='is_staff=True'):
        User.objects.create_superuser(
            phone_number='+14155550105',
            username='admin',
            password='secret-pass-123',
            is_staff=False,
        )


def test_soft_deleted_user_cannot_be_found_for_login(user):
    user.soft_delete()

    with pytest.raises(User.DoesNotExist):
        User.objects.get_by_natural_key(str(user.phone_number))


def test_phone_otp_and_address_str():
    otp = PhoneOTP(phone_number='+14155550107', purpose=PhoneOTP.Purpose.LOGIN)
    address = AddressFactory.build(
        full_name='Saad Akbar', line1='12 Mall Road', city='Lahore'
    )

    assert str(otp) == '+14155550107 (login)'
    assert str(address) == 'Saad Akbar, 12 Mall Road, Lahore'
