import pytest

from users.forms import UserChangeAdminForm, UserCreationAdminForm
from users.models import User

pytestmark = pytest.mark.django_db

STRONG_PASSWORD = 'Marketplace-2026!'


@pytest.fixture
def deleted_user():
    user = User.objects.create_user(
        phone_number='+14155550177',
        username='Ghost',
        password=STRONG_PASSWORD,
    )
    user.soft_delete()
    return user


def creation_form(**overrides):
    data = {
        'phone_number': '+14155550178',
        'username': 'fresh',
        'usable_password': 'true',
        'password1': STRONG_PASSWORD,
        'password2': STRONG_PASSWORD,
        **overrides,
    }
    return UserCreationAdminForm(data=data)


def change_form(user, **overrides):
    data = {
        'phone_number': str(user.phone_number),
        'username': user.username,
        'date_joined': user.date_joined.strftime('%Y-%m-%d %H:%M:%S'),
        **overrides,
    }
    return UserChangeAdminForm(data=data, instance=user)


def test_creation_rejects_phone_number_of_deleted_user(deleted_user):
    form = creation_form(phone_number=str(deleted_user.phone_number))

    assert not form.is_valid()
    assert 'already exists' in form.errors['phone_number'][0]


def test_creation_rejects_username_of_deleted_user_case_insensitively(
    deleted_user,
):
    form = creation_form(username='ghost')

    assert not form.is_valid()
    assert 'already exists' in form.errors['username'][0]


def test_creation_accepts_unused_values(deleted_user):
    form = creation_form()

    assert form.is_valid(), form.errors


def test_change_keeps_own_values_valid(user):
    form = change_form(user)

    assert form.is_valid(), form.errors


def test_change_rejects_values_of_deleted_user(user, deleted_user):
    form = change_form(
        user,
        phone_number=str(deleted_user.phone_number),
        username='GHOST',
    )

    assert not form.is_valid()
    assert set(form.errors) == {'phone_number', 'username'}
