import pytest
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken

from users.models import User
from users.tests.factories import UserFactory

pytestmark = pytest.mark.django_db

ME_URL = reverse('me')


class TestMe:
    def test_returns_own_profile(self, auth_client, user):
        response = auth_client.get(ME_URL)

        assert response.status_code == status.HTTP_200_OK
        assert response.data['email'] == user.email
        assert response.data['username'] == user.username
        assert response.data['phone_number'] == ''
        assert response.data['avatar'] is None

    def test_requires_authentication(self, api_client):
        response = api_client.get(ME_URL)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_put_is_not_allowed(self, auth_client):
        response = auth_client.put(ME_URL, {'bio': 'Hi'})

        assert response.status_code == status.HTTP_405_METHOD_NOT_ALLOWED

    def test_updates_profile_fields(self, auth_client, user):
        response = auth_client.patch(
            ME_URL, {'bio': 'Selling vintage cameras.'}
        )

        assert response.status_code == status.HTTP_200_OK
        user.refresh_from_db()
        assert user.bio == 'Selling vintage cameras.'

    def test_ignores_email_changes(self, auth_client, user):
        original_email = user.email

        response = auth_client.patch(ME_URL, {'email': 'new@example.com'})

        assert response.status_code == status.HTTP_200_OK
        user.refresh_from_db()
        assert user.email == original_email

    @pytest.mark.parametrize(
        ('raw', 'stored'),
        [
            ('+923001234567', '+923001234567'),
            ('+92 300 1234567', '+923001234567'),
            ('+1 (415) 555-0123', '+14155550123'),
        ],
    )
    def test_sets_an_optional_phone_number(
        self, auth_client, user, raw, stored
    ):
        response = auth_client.patch(ME_URL, {'phone_number': raw})

        assert response.status_code == status.HTTP_200_OK
        assert response.data['phone_number'] == stored
        user.refresh_from_db()
        assert str(user.phone_number) == stored

    @pytest.mark.parametrize(
        'raw',
        ['+92300abcdefg', '+92 300 1234567 ext. 5', '03001234567', '+92300'],
    )
    def test_rejects_a_malformed_phone_number(self, auth_client, user, raw):
        response = auth_client.patch(ME_URL, {'phone_number': raw})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'phone_number'}
        user.refresh_from_db()
        assert not user.phone_number

    def test_empty_phone_number_clears_it(self, auth_client, user):
        user.phone_number = '+923001234567'
        user.save(update_fields=['phone_number'])

        response = auth_client.patch(ME_URL, {'phone_number': ''})

        assert response.status_code == status.HTTP_200_OK
        user.refresh_from_db()
        assert not user.phone_number

    def test_allows_changing_case_of_own_username(self, auth_client, user):
        response = auth_client.patch(
            ME_URL, {'username': user.username.upper()}
        )

        assert response.status_code == status.HTTP_200_OK

    def test_rejects_taken_username(self, auth_client):
        UserFactory(username='taken')

        response = auth_client.patch(ME_URL, {'username': 'Taken'})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'already taken' in str(response.data['username'])

    def test_rejects_reserved_username(self, auth_client):
        response = auth_client.patch(ME_URL, {'username': 'me'})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'reserved' in str(response.data['username'])

    @pytest.mark.parametrize(
        ('field', 'value'),
        [
            ('username', 'new user'),
            ('username', 'a' * 151),
            ('first_name', 'a' * 151),
            ('last_name', 'a' * 151),
        ],
    )
    def test_rejects_invalid_values(self, auth_client, user, field, value):
        response = auth_client.patch(ME_URL, {field: value})

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {field}
        user.refresh_from_db()
        assert getattr(user, field) != value

    def test_ignores_read_only_date_joined(self, auth_client, user):
        original = user.date_joined

        auth_client.patch(ME_URL, {'date_joined': '2000-01-01T00:00:00Z'})

        user.refresh_from_db()
        assert user.date_joined == original

    def test_uploads_avatar_to_media_storage(
        self, auth_client, user, make_image
    ):
        response = auth_client.patch(
            ME_URL, {'avatar': make_image()}, format='multipart'
        )

        assert response.status_code == status.HTTP_200_OK
        user.refresh_from_db()
        assert user.avatar.name.startswith('avatars/')
        assert default_storage.exists(user.avatar.name)
        assert response.data['avatar'] == (
            f'http://testserver/media/{user.avatar.name}'
        )

    @pytest.mark.parametrize(
        ('image_format', 'name'),
        [('JPEG', 'photo.jpg'), ('PNG', 'photo.png'), ('WEBP', 'photo.webp')],
    )
    def test_accepts_supported_formats(
        self, auth_client, make_image, image_format, name
    ):
        response = auth_client.patch(
            ME_URL,
            {'avatar': make_image(image_format, name)},
            format='multipart',
        )

        assert response.status_code == status.HTTP_200_OK

    def test_rejects_a_file_that_is_not_an_image(self, auth_client, user):
        fake_image = SimpleUploadedFile('avatar.png', b'not an image')

        response = auth_client.patch(
            ME_URL, {'avatar': fake_image}, format='multipart'
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert set(response.data) == {'avatar'}
        user.refresh_from_db()
        assert not user.avatar

    def test_patch_leaves_fields_not_sent_unchanged(
        self, auth_client, user, make_image
    ):
        user.bio = 'Collector of rare books.'
        user.first_name = 'Saad'
        user.save(update_fields=['bio', 'first_name'])

        auth_client.patch(ME_URL, {'avatar': make_image()}, format='multipart')

        user.refresh_from_db()
        assert user.bio == 'Collector of rare books.'
        assert user.first_name == 'Saad'

    def test_patch_with_empty_value_clears_field(self, auth_client, user):
        user.bio = 'Collector of rare books.'
        user.save(update_fields=['bio'])

        auth_client.patch(ME_URL, {'bio': ''})

        user.refresh_from_db()
        assert user.bio == ''

    def test_rejects_unsupported_image_format(self, auth_client, make_image):
        response = auth_client.patch(
            ME_URL,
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
            ME_URL, {'avatar': make_image()}, format='multipart'
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'MB or smaller' in str(response.data['avatar'])

    def test_removes_avatar(self, auth_client, user):
        user.avatar.save('old.png', ContentFile(b'old'))

        response = auth_client.patch(ME_URL, {'avatar': None}, format='json')

        assert response.status_code == status.HTTP_200_OK
        assert response.data['avatar'] is None
        user.refresh_from_db()
        assert not user.avatar

    def test_delete_soft_deletes_account(self, auth_client, user):
        response = auth_client.delete(ME_URL)

        assert response.status_code == status.HTTP_204_NO_CONTENT
        assert User.all_objects.get(pk=user.pk).is_deleted

    def test_deleted_account_tokens_stop_working(self, api_client, user):
        access = RefreshToken.for_user(user).access_token
        api_client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')

        api_client.delete(ME_URL)
        response = api_client.get(ME_URL)

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


class TestPublicProfile:
    def profile_url(self, username):
        return reverse('public_profile', args=[username])

    def test_returns_public_fields_only(self, api_client, user):
        response = api_client.get(self.profile_url(user.username))

        assert response.status_code == status.HTTP_200_OK
        assert response.data['username'] == user.username
        assert 'phone_number' not in response.data
        assert 'email' not in response.data

    def test_unknown_username_returns_404(self, api_client):
        response = api_client.get(self.profile_url('nobody'))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_deleted_user_returns_404(self, api_client, user):
        user.soft_delete()

        response = api_client.get(self.profile_url(user.username))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_unverified_user_returns_404(self, api_client):
        unverified = UserFactory(unverified=True)

        response = api_client.get(self.profile_url(unverified.username))

        assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_returns_absolute_avatar_url(self, api_client, user):
        user.avatar.save('face.png', ContentFile(b'face'))

        response = api_client.get(self.profile_url(user.username))

        assert response.data['avatar'] == (
            f'http://testserver/media/{user.avatar.name}'
        )

    def test_uses_one_query(self, api_client, user, django_assert_num_queries):
        with django_assert_num_queries(1):
            api_client.get(self.profile_url(user.username))


class TestDeletedAccountTokens:
    def issue_tokens(self, user):
        refresh = RefreshToken.for_user(user)
        return {'refresh': str(refresh), 'access': str(refresh.access_token)}

    def test_refresh_after_delete_returns_401(self, api_client, user):
        tokens = self.issue_tokens(user)
        api_client.credentials(HTTP_AUTHORIZATION=f'Bearer {tokens["access"]}')
        api_client.delete(ME_URL)
        api_client.credentials()

        response = api_client.post(
            reverse('token_refresh'), {'refresh': tokens['refresh']}
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_refresh_of_admin_deleted_user_returns_401(self, api_client, user):
        tokens = self.issue_tokens(user)
        user.soft_delete()

        response = api_client.post(
            reverse('token_refresh'), {'refresh': tokens['refresh']}
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_old_tokens_stay_revoked_after_restore(self, api_client, user):
        old_tokens = self.issue_tokens(user)
        api_client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {old_tokens["access"]}'
        )
        api_client.delete(ME_URL)
        user.restore()
        api_client.credentials()

        response = api_client.post(
            reverse('token_refresh'), {'refresh': old_tokens['refresh']}
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED
