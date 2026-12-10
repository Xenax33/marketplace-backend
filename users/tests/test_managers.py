import pytest

from users.models import User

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
