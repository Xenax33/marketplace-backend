import pytest
from django.urls import reverse
from rest_framework import status

from users.models import User
from users.tests.factories import UserFactory
from users.tests.helpers import wrong_code

pytestmark = pytest.mark.django_db

PHONE_NUMBER = '+14155550199'
STRONG_PASSWORD = 'Marketplace-2026!'


def signup(api_client, **overrides):
    payload = {
        'phone_number': PHONE_NUMBER,
        'username': 'newuser',
        'password': STRONG_PASSWORD,
        **overrides,
    }
    return api_client.post(reverse('signup'), payload, format='json')


def verify(api_client, url_name, phone_number, code):
    return api_client.post(
        reverse(url_name),
        {'phone_number': str(phone_number), 'otp': code},
        format='json',
    )


def request_login(api_client, phone_number):
    return api_client.post(
        reverse('login'), {'phone_number': str(phone_number)}, format='json'
    )


def last_code(otp_outbox):
    return otp_outbox[-1][1]


class TestSignup:
    def test_creates_unverified_user_and_sends_code(
        self, api_client, otp_outbox
    ):
        response = signup(api_client)

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data == {
            'phone_number': PHONE_NUMBER,
            'username': 'newuser',
        }
        user = User.objects.get(phone_number=PHONE_NUMBER)
        assert user.phone_verified_at is None
        assert user.check_password(STRONG_PASSWORD)
        assert otp_outbox[0][0] == PHONE_NUMBER

    def test_rejects_registered_phone_number(self, api_client):
        UserFactory(phone_number=PHONE_NUMBER)

        response = signup(api_client)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Please log in' in str(response.data['phone_number'])

    def test_rejects_phone_number_of_soft_deleted_account(self, api_client):
        UserFactory(phone_number=PHONE_NUMBER).soft_delete()

        response = signup(api_client)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Please log in' in str(response.data['phone_number'])

    def test_overwrites_unverified_account(self, api_client):
        UserFactory(phone_number=PHONE_NUMBER, unverified=True)

        response = signup(api_client, username='renamed')

        assert response.status_code == status.HTTP_201_CREATED
        user = User.objects.get(phone_number=PHONE_NUMBER)
        assert user.username == 'renamed'
        assert user.check_password(STRONG_PASSWORD)

    def test_never_overwrites_unverified_staff_account(self, api_client):
        staff = UserFactory(
            phone_number=PHONE_NUMBER, unverified=True, is_staff=True
        )

        response = signup(api_client)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Please log in' in str(response.data['phone_number'])
        staff.refresh_from_db()
        assert not staff.check_password(STRONG_PASSWORD)

    def test_rejects_unverified_disabled_account(self, api_client):
        UserFactory(
            phone_number=PHONE_NUMBER, unverified=True, is_active=False
        )

        response = signup(api_client)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'disabled' in str(response.data['phone_number'])

    def test_rejects_taken_username_case_insensitively(self, api_client):
        UserFactory(username='TakenName')

        response = signup(api_client, username='takenname')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'already taken' in str(response.data['username'])

    def test_rejects_username_of_soft_deleted_account(self, api_client):
        UserFactory(username='ghost').soft_delete()

        response = signup(api_client, username='ghost')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'already taken' in str(response.data['username'])

    def test_rejects_weak_password(self, api_client):
        response = signup(api_client, password='12345678')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'password' in response.data

    def test_rejects_invalid_phone_number(self, api_client):
        response = signup(api_client, phone_number='12345')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'phone_number' in response.data

    def test_resend_within_cooldown_is_throttled(self, api_client):
        signup(api_client)

        response = signup(api_client)

        assert response.status_code == status.HTTP_429_TOO_MANY_REQUESTS


class TestSignupVerify:
    def test_verifies_phone_and_returns_tokens(self, api_client, otp_outbox):
        signup(api_client)

        response = verify(
            api_client, 'signup_verify', PHONE_NUMBER, last_code(otp_outbox)
        )

        assert response.status_code == status.HTTP_200_OK
        assert set(response.data) == {'access', 'refresh'}
        user = User.objects.get(phone_number=PHONE_NUMBER)
        assert user.phone_verified_at is not None
        assert user.last_login is not None

    def test_rejects_wrong_code(self, api_client, otp_outbox):
        signup(api_client)
        code = last_code(otp_outbox)

        response = verify(
            api_client, 'signup_verify', PHONE_NUMBER, wrong_code(code)
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'otp' in response.data

    def test_rejects_non_digit_code(self, api_client):
        response = verify(api_client, 'signup_verify', PHONE_NUMBER, 'abcdef')

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'otp' in response.data


class TestLogin:
    def test_sends_code_to_verified_user(self, api_client, user, otp_outbox):
        response = request_login(api_client, user.phone_number)

        assert response.status_code == status.HTTP_200_OK
        assert otp_outbox[0][0] == str(user.phone_number)

    def test_rejects_unknown_phone_number(self, api_client):
        response = request_login(api_client, PHONE_NUMBER)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Please sign up' in str(response.data['phone_number'])

    def test_rejects_unverified_user(self, api_client):
        user = UserFactory(unverified=True)

        response = request_login(api_client, user.phone_number)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'Please sign up' in str(response.data['phone_number'])

    def test_rejects_disabled_user(self, api_client):
        user = UserFactory(is_active=False)

        response = request_login(api_client, user.phone_number)

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert 'disabled' in str(response.data['phone_number'])


class TestLoginVerify:
    def test_returns_tokens(self, api_client, user, otp_outbox):
        request_login(api_client, user.phone_number)

        response = verify(
            api_client,
            'login_verify',
            user.phone_number,
            last_code(otp_outbox),
        )

        assert response.status_code == status.HTTP_200_OK
        assert set(response.data) == {'access', 'refresh'}
        user.refresh_from_db()
        assert user.last_login is not None

    def test_restores_soft_deleted_user(self, api_client, user, otp_outbox):
        user.soft_delete()
        request_login(api_client, user.phone_number)

        response = verify(
            api_client,
            'login_verify',
            user.phone_number,
            last_code(otp_outbox),
        )

        assert response.status_code == status.HTTP_200_OK
        user.refresh_from_db()
        assert not user.is_deleted


class TestTokens:
    def login(self, api_client, user, otp_outbox):
        request_login(api_client, user.phone_number)
        response = verify(
            api_client,
            'login_verify',
            user.phone_number,
            last_code(otp_outbox),
        )
        return response.data

    def test_refresh_rotates_and_blacklists_old_token(
        self, api_client, user, otp_outbox
    ):
        tokens = self.login(api_client, user, otp_outbox)
        url = reverse('token_refresh')

        first = api_client.post(url, {'refresh': tokens['refresh']})
        second = api_client.post(url, {'refresh': tokens['refresh']})

        assert first.status_code == status.HTTP_200_OK
        assert first.data['refresh'] != tokens['refresh']
        assert second.status_code == status.HTTP_401_UNAUTHORIZED

    def test_logout_blacklists_refresh_token(
        self, api_client, user, otp_outbox
    ):
        tokens = self.login(api_client, user, otp_outbox)

        logout = api_client.post(
            reverse('logout'), {'refresh': tokens['refresh']}
        )
        refresh = api_client.post(
            reverse('token_refresh'), {'refresh': tokens['refresh']}
        )

        assert logout.status_code == status.HTTP_200_OK
        assert refresh.status_code == status.HTTP_401_UNAUTHORIZED
