import pytest
from django.urls import reverse

from users.models import User
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

STRONG_PASSWORD = 'Marketplace-2026!'


@pytest.fixture
def admin_client(client):
    client.force_login(UserFactory(is_staff=True, is_superuser=True))
    return client


def test_user_created_in_admin_is_phone_verified(admin_client):
    response = admin_client.post(
        reverse('admin:users_user_add'),
        {
            'phone_number': '+14155550150',
            'username': 'staffer',
            'usable_password': 'true',
            'password1': STRONG_PASSWORD,
            'password2': STRONG_PASSWORD,
        },
    )

    assert response.status_code == 302
    user = User.objects.get(username='staffer')
    assert user.phone_verified_at is not None


def test_user_list_shows_soft_deleted_users(admin_client):
    deleted_user = UserFactory()
    deleted_user.soft_delete()

    response = admin_client.get(reverse('admin:users_user_changelist'))

    assert response.status_code == 200
    assert deleted_user.username in response.content.decode()


def test_restore_action_restores_users(admin_client):
    deleted_user = UserFactory()
    deleted_user.soft_delete()

    admin_client.post(
        reverse('admin:users_user_changelist'),
        {'action': 'restore_selected', '_selected_action': [deleted_user.pk]},
    )

    deleted_user.refresh_from_db()
    assert not deleted_user.is_deleted


def test_delete_confirmation_page_is_not_blocked(admin_client):
    target = UserFactory()

    response = admin_client.get(
        reverse('admin:users_user_delete', args=[target.pk])
    )

    assert response.status_code == 200
    assert target.username in response.content.decode()
