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


class TestUserAdmin:
    def test_created_user_is_email_verified(self, admin_client):
        response = admin_client.post(
            reverse('admin:users_user_add'),
            {
                'email': 'Staffer@Example.com',
                'username': 'staffer',
                'usable_password': 'true',
                'password1': STRONG_PASSWORD,
                'password2': STRONG_PASSWORD,
            },
        )

        assert response.status_code == 302
        user = User.objects.get(username='staffer')
        assert user.email_verified_at is not None
        assert user.email == 'staffer@example.com'

    def test_list_shows_soft_deleted_users(self, admin_client):
        deleted_user = UserFactory()
        deleted_user.soft_delete()

        response = admin_client.get(reverse('admin:users_user_changelist'))

        assert response.status_code == 200
        assert deleted_user.username in response.content.decode()

    def test_restore_action_restores_users(self, admin_client):
        deleted_user = UserFactory()
        deleted_user.soft_delete()

        admin_client.post(
            reverse('admin:users_user_changelist'),
            {
                'action': 'restore_selected',
                '_selected_action': [deleted_user.pk],
            },
        )

        deleted_user.refresh_from_db()
        assert not deleted_user.is_deleted

    def test_delete_confirmation_page_is_not_blocked(self, admin_client):
        target = UserFactory()

        response = admin_client.get(
            reverse('admin:users_user_delete', args=[target.pk])
        )

        assert response.status_code == 200
        assert target.username in response.content.decode()

    def test_add_rejects_email_and_username_of_deleted_user(
        self, admin_client
    ):
        deleted_user = UserFactory(username='Ghost')
        deleted_user.soft_delete()

        response = admin_client.post(
            reverse('admin:users_user_add'),
            {
                'email': deleted_user.email.upper(),
                'username': 'ghost',
                'usable_password': 'true',
                'password1': STRONG_PASSWORD,
                'password2': STRONG_PASSWORD,
            },
        )

        assert response.status_code == 200
        errors = response.context['adminform'].form.errors
        assert set(errors) == {'email', 'username'}
        assert not User.all_objects.filter(username='ghost').exists()

    def test_add_rejects_invalid_email(self, admin_client):
        response = admin_client.post(
            reverse('admin:users_user_add'),
            {
                'email': 'not-an-email',
                'username': 'staffer',
                'usable_password': 'true',
                'password1': STRONG_PASSWORD,
                'password2': STRONG_PASSWORD,
            },
        )

        assert response.status_code == 200
        errors = response.context['adminform'].form.errors
        assert set(errors) == {'email'}

    @pytest.mark.parametrize(
        ('is_null', 'shown', 'hidden'),
        [('True', 'alive', 'ghost'), ('False', 'ghost', 'alive')],
    )
    def test_deleted_at_filter_separates_live_and_deleted_users(
        self, admin_client, is_null, shown, hidden
    ):
        UserFactory(username='alive')
        UserFactory(username='ghost').soft_delete()

        response = admin_client.get(
            reverse('admin:users_user_changelist'),
            {'deleted_at__isnull': is_null},
        )

        usernames = [
            user.username for user in response.context['cl'].result_list
        ]
        assert shown in usernames
        assert hidden not in usernames
