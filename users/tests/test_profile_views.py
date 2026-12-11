import pytest
from django.urls import reverse
from rest_framework import status

from core.tests.fakes import FAKE_PUBLIC_ID
from users.models import User
from users.services import issue_tokens
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

MY_PROFILE_URL = reverse('my_profile')


def public_profile_url(username):
    return reverse('public_profile', args=[username])


class TestMyProfile:
    def test_returns_own_profile(self, auth_client, user):
        response = auth_client.get(MY_PROFILE_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['username'] == user.username
        assert response.data['phone_number'] == str(user.phone_number)
        assert response.data['avatar'] is None

    def test_requires_authentication(self, api_client):
        response = api_client.get(MY_PROFILE_URL)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_put_is_not_allowed(self, auth_client):
        response = auth_client.put(MY_PROFILE_URL, {'bio': 'Hi'})

        assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

    def test_updates_profile_fields(self, auth_client, user):
        response = auth_client.patch(
            MY_PROFILE_URL, {'bio': 'Selling vintage cameras.'}
        )

        assert response.status_code == status.HTTP_200_OK
        user.refresh_from_db()
        assert user.bio == 'Selling vintage cameras.'

    def test_ignores_phone_number_changes(self, auth_client, user):
        original_phone = str(user.phone_number)

        auth_client.patch(MY_PROFILE_URL, {'phone_number': '+14155550177'})

        user.refresh_from_db()
        assert str(user.phone_number) == original_phone

    def test_allows_changing_case_of_own_username(self, auth_client, user):
        response = auth_client.patch(
            MY_PROFILE_URL, {'username': user.username.upper()}
        )

        assert response.status_code == status.HTTP_200_OK

    def test_rejects_taken_username(self, auth_client):
        UserFactory(username='taken')

        response = auth_client.patch(MY_PROFILE_URL, {'username': 'Taken'})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'already taken' in str(response.data['username'])

    def test_rejects_reserved_username(self, auth_client):
        response = auth_client.patch(MY_PROFILE_URL, {'username': 'me'})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'reserved' in str(response.data['username'])

    def test_uploads_avatar_to_cloudinary(
        self, auth_client, user, make_image, fake_cloudinary_upload
    ):
        response = auth_client.patch(
            MY_PROFILE_URL, {'avatar': make_image()}, format='multipart'
        )

        assert response.status_code == status.HTTP_200_OK
        assert FAKE_PUBLIC_ID in response.data['avatar']
        assert response.data['avatar'].startswith('https://')
        assert fake_cloudinary_upload[0]['folder'] == 'avatars'
        user.refresh_from_db()
        assert user.avatar.public_id == FAKE_PUBLIC_ID

    def test_patch_leaves_fields_not_sent_unchanged(
        self, auth_client, user, make_image
    ):
        user.bio = 'Collector of rare books.'
        user.first_name = 'Saad'
        user.save(update_fields=['bio', 'first_name'])

        auth_client.patch(
            MY_PROFILE_URL, {'avatar': make_image()}, format='multipart'
        )

        user.refresh_from_db()
        assert user.bio == 'Collector of rare books.'
        assert user.first_name == 'Saad'

    def test_patch_with_empty_value_clears_field(self, auth_client, user):
        user.bio = 'Collector of rare books.'
        user.save(update_fields=['bio'])

        auth_client.patch(MY_PROFILE_URL, {'bio': ''})

        user.refresh_from_db()
        assert user.bio == ''

    def test_rejects_unsupported_image_format(self, auth_client, make_image):
        response = auth_client.patch(
            MY_PROFILE_URL,
            {'avatar': make_image('GIF', 'image.gif')},
            format='multipart',
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'JPEG, PNG or WebP' in str(response.data['avatar'])

    def test_rejects_oversized_image(
        self, auth_client, make_image, monkeypatch
    ):
        monkeypatch.setattr('core.validators.MAX_IMAGE_SIZE_MB', 0)

        response = auth_client.patch(
            MY_PROFILE_URL, {'avatar': make_image()}, format='multipart'
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'MB or smaller' in str(response.data['avatar'])

    def test_removes_avatar(self, auth_client, user):
        user.avatar = f'image/upload/v1/{FAKE_PUBLIC_ID}.png'
        user.save(update_fields=['avatar'])

        response = auth_client.patch(
            MY_PROFILE_URL, {'avatar': None}, format='json'
        )

        assert response.status_code == status.HTTP_200_OK
        user.refresh_from_db()
        assert user.avatar is None

    def test_delete_soft_deletes_account(self, auth_client, user):
        response = auth_client.delete(MY_PROFILE_URL)

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert User.all_objects.get(pk=user.pk).is_deleted

    def test_deleted_account_tokens_stop_working(self, api_client, user):
        tokens = issue_tokens(user)
        api_client.credentials(HTTP_AUTHORIZATION=f'Bearer {tokens["access"]}')

        api_client.delete(MY_PROFILE_URL)
        response = api_client.get(MY_PROFILE_URL)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


class TestPublicProfile:
    def test_returns_public_fields_only(self, api_client, user):
        response = api_client.get(public_profile_url(user.username))

        assert response.status_code == status.HTTP_200_OK
        assert response.data['username'] == user.username
        assert 'phone_number' not in response.data
        assert 'email' not in response.data

    def test_unknown_username_returns_404(self, api_client):
        response = api_client.get(public_profile_url('nobody'))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_deleted_user_returns_404(self, api_client, user):
        user.soft_delete()

        response = api_client.get(public_profile_url(user.username))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_unverified_user_returns_404(self, api_client):
        unverified = UserFactory(unverified=True)

        response = api_client.get(public_profile_url(unverified.username))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_uses_one_query(self, api_client, user, django_assert_num_queries):
        with django_assert_num_queries(1):
            api_client.get(public_profile_url(user.username))


class TestDeletedAccountTokens:
    def test_refresh_after_delete_returns_401(self, api_client, user):
        tokens = issue_tokens(user)
        api_client.credentials(HTTP_AUTHORIZATION=f'Bearer {tokens["access"]}')
        api_client.delete(MY_PROFILE_URL)
        api_client.credentials()

        response = api_client.post(
            reverse('token_refresh'), {'refresh': tokens['refresh']}
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_refresh_of_admin_deleted_user_returns_401(self, api_client, user):
        tokens = issue_tokens(user)
        user.soft_delete()

        response = api_client.post(
            reverse('token_refresh'), {'refresh': tokens['refresh']}
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_old_tokens_stay_revoked_after_restore(self, api_client, user):
        old_tokens = issue_tokens(user)
        api_client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {old_tokens["access"]}'
        )
        api_client.delete(MY_PROFILE_URL)
        user.restore()
        api_client.credentials()

        response = api_client.post(
            reverse('token_refresh'), {'refresh': old_tokens['refresh']}
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
